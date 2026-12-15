"""Unit tests mapped 1-to-1 to specs/telemetry_trace_session.md scenarios."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import unittest

from telemetry_capture import (
    DownstreamEvalDiagnostics,
    Span,
    TelemetryCollector,
    TelemetryConfig,
    grade_session_assumption_recovery,
    grade_trace_tool_call,
)
from telemetry_demo import run_demo


class TestTelemetryCapture(unittest.TestCase):
    """Offline checks for telemetry capture prerequisites, spans, traces, and sessions."""

    def test_scenario_1_trace_vs_session_scope_separation(self) -> None:
        """Trace grading checks one turn's tool call; Session grading checks cross-turn recovery."""
        cfg = TelemetryConfig(cloud_trace_enabled=True, gcs_eval_bucket="gs://eval-out")
        collector = TelemetryCollector(cfg)

        t1 = collector.record_turn(
            session_id="conv_1",
            model_input="Check quota",
            spans=[
                Span.from_dict(
                    span_id="sp1",
                    kind="tool_call",
                    name="lookup_quota",
                    duration_ms=50,
                    payload={"region": "us-east1"},
                )
            ],
            model_response="us-east1 checked.",
        )
        t2 = collector.record_turn(
            session_id="conv_1",
            model_input="Actually us-west1",
            spans=[
                Span.from_dict(
                    span_id="sp2",
                    kind="tool_call",
                    name="lookup_quota",
                    duration_ms=55,
                    payload={"region": "us-west1"},
                )
            ],
            model_response="us-west1 checked.",
        )
        assert t1 is not None and t2 is not None
        session = collector.recorded_sessions()[0]

        self.assertFalse(grade_trace_tool_call(t1, "lookup_quota", ("region", "us-west1")))
        self.assertTrue(grade_trace_tool_call(t2, "lookup_quota", ("region", "us-west1")))
        self.assertTrue(
            grade_session_assumption_recovery(
                session,
                initial_param=("region", "us-east1"),
                recovered_param=("region", "us-west1"),
            )
        )

    def test_scenario_2_prerequisites_validate_console_and_sdk(self) -> None:
        """validate_prerequisites flags missing Cloud Trace, GCS bucket, or SDK creds."""
        incomplete = TelemetryConfig(
            cloud_trace_enabled=False,
            gcs_eval_bucket="bad-bucket",
            sdk_mode=True,
            gcp_project="",
            env_vars_configured=False,
            gcloud_installed=False,
        )
        missing = incomplete.validate_prerequisites()
        self.assertEqual(
            missing,
            [
                "cloud_trace_disabled",
                "invalid_or_missing_gcs_bucket",
                "sdk_env_vars_not_configured",
                "gcloud_cli_not_installed",
                "missing_gcp_project_access",
            ],
        )

        complete = TelemetryConfig(
            cloud_trace_enabled=True,
            gcs_eval_bucket="gs://valid-eval-bucket",
            sdk_mode=True,
            gcp_project="my-gcp-project",
            env_vars_configured=True,
            gcloud_installed=True,
        )
        self.assertEqual(complete.validate_prerequisites(), [])

    def test_scenario_3_disabled_cloud_trace_flags_telemetry_gap(self) -> None:
        """Empty trace counts flag TELEMETRY_GAP instead of misleading pass status."""
        collector = TelemetryCollector(
            TelemetryConfig(cloud_trace_enabled=False, gcs_eval_bucket="gs://eval-out")
        )
        recorded = collector.record_turn(
            session_id="s_off",
            model_input="Help",
            spans=[Span.from_dict(span_id="sp1", kind="model_call", name="gemini", duration_ms=100)],
            model_response="Reply",
        )
        self.assertIsNone(recorded)

        diag = DownstreamEvalDiagnostics(collector)
        status = diag.diagnose_readiness()
        cycle = diag.run_downstream_cycle(
            expected_tool="lookup_quota",
            initial_param=("region", "us-east1"),
            recovered_param=("region", "us-west1"),
        )
        self.assertEqual(status["status"], "TELEMETRY_GAP")
        self.assertEqual(status["counts"], {"sessions": 0, "invocations": 0})
        self.assertEqual(cycle["status"], "TELEMETRY_GAP")

    def test_scenario_4_enabled_telemetry_builds_frozen_traces_from_spans(self) -> None:
        """Enabled collector records ordered spans inside an immutable Trace under Session."""
        collector = TelemetryCollector(
            TelemetryConfig(cloud_trace_enabled=True, gcs_eval_bucket="gs://eval-out")
        )
        trace = collector.record_turn(
            session_id="s_live",
            model_input="Inspect billing",
            spans=[
                Span.from_dict(span_id="m1", kind="model_call", name="gemini", duration_ms=120),
                Span.from_dict(span_id="t1", kind="tool_call", name="billing_api", duration_ms=45),
            ],
            model_response="Billing status OK.",
        )
        assert trace is not None
        self.assertEqual([s.kind for s in trace.spans], ["model_call", "tool_call"])
        with self.assertRaises(FrozenInstanceError):
            trace.model_response = "mutated"  # type: ignore[misc]

    def test_scenario_5_downstream_pipeline_consumes_recorded_telemetry(self) -> None:
        """Offline eval, session checks, clustering, and monitor rate match recorded counts."""
        collector = TelemetryCollector(
            TelemetryConfig(cloud_trace_enabled=True, gcs_eval_bucket="gs://eval-out")
        )
        collector.record_turn(
            session_id="s1",
            model_input="Turn 1",
            spans=[
                Span.from_dict(
                    span_id="s1a",
                    kind="tool_call",
                    name="lookup_quota",
                    duration_ms=40,
                    payload={"region": "us-east1"},
                )
            ],
            model_response="r1",
        )
        collector.record_turn(
            session_id="s1",
            model_input="Turn 2",
            spans=[
                Span.from_dict(
                    span_id="s1b",
                    kind="tool_call",
                    name="lookup_quota",
                    duration_ms=42,
                    payload={"region": "us-west1"},
                )
            ],
            model_response="r2",
        )
        diag = DownstreamEvalDiagnostics(collector)
        result = diag.run_downstream_cycle(
            expected_tool="lookup_quota",
            initial_param=("region", "us-east1"),
            recovered_param=("region", "us-west1"),
        )
        self.assertEqual(result["scored_sessions"], 1)
        self.assertEqual(result["scored_traces"], 2)
        self.assertEqual(result["trace_target_matches"], 1)
        self.assertEqual(result["session_recovery_rate"], 1.0)
        self.assertEqual(result["issue_clusters"], {"unrecovered_tool_param": ["s1_t1"]})

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end telemetry demo completes cleanly offline."""
        out = run_demo()
        self.assertEqual(out["uninstrumented_status"], "TELEMETRY_GAP")
        self.assertEqual(out["instrumented_missing_prereqs"], [])
        self.assertEqual(out["readiness"]["status"], "READY")
        self.assertEqual(out["downstream_eval_cycle"]["session_recovery_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
