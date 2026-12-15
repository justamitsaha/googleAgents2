"""Unit tests mapped 1-to-1 to specs/otel_and_bq_telemetry.md scenarios."""

from __future__ import annotations

import unittest

from emit_telemetry_demo import run_demo
from otel_telemetry_emitter import (
    BigQueryAgentAnalyticsPlugin,
    InferenceEvent,
    InstrumentedADKRunner,
    InvokeAgentSpan,
    TelemetryEmitter,
    score_metrics_from_telemetry,
    validate_otel_env,
)


class TestOtelTelemetryEmitter(unittest.TestCase):
    """Offline tests verifying OTel attributes, GCS offload, and BigQuery analytics plugin."""

    def test_scenario_1_env_validation_text_only_vs_multimodal(self) -> None:
        """Text-only requires 3 vars; multimodal additionally requires 3 GCS upload vars."""
        text_only = {
            "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
            "OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental",
            "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "EVENT_ONLY",
        }
        self.assertEqual(validate_otel_env(text_only, multimodal=False), [])
        mm_issues = validate_otel_env(text_only, multimodal=True)
        self.assertEqual(len(mm_issues), 3)

        multimodal = {
            **text_only,
            "OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT": "jsonl",
            "OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK": "upload",
            "OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH": "gs://eval-media-bucket/traces",
        }
        self.assertEqual(validate_otel_env(multimodal, multimodal=True), [])

    def test_scenario_2_missing_attribute_silently_yields_empty_metric(self) -> None:
        """Missing gen_ai.tool.definitions emits cleanly but strips tool_use metric signal."""
        span = InvokeAgentSpan(
            trace_id="t1",
            attributes={"gen_ai.agent.name": "a1", "gen_ai.conversation.id": "conv1"},
        )
        event = InferenceEvent(
            event_name="gen_ai.client.inference.operation.details",
            attributes={
                "gen_ai.input.messages": ["hi"],
                "gen_ai.output.messages": ["hello"],
                # gen_ai.tool.definitions intentionally omitted
            },
        )
        scores = score_metrics_from_telemetry(span, event)
        self.assertEqual(scores["response_quality"], 1.0)
        self.assertIsNone(scores["tool_use"])

    def test_scenario_3_multimodal_offload_keeps_spans_compact(self) -> None:
        """Oversized multimodal payload writes to GCS JSONL reference instead of bloating span."""
        env = {
            "OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT": "jsonl",
            "OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK": "upload",
            "OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH": "gs://bucket/prefix",
        }
        emitter = TelemetryEmitter(env=env, max_inline_bytes=128)
        result = emitter.emit_turn(
            trace_id="tr_img_1",
            span_attrs={"gen_ai.agent.name": "a", "gen_ai.conversation.id": "c"},
            inference_attrs={"gen_ai.output.messages": ["ok"]},
            inline_attachment="X" * 500,
        )
        uri = result["offloaded_uri"]
        self.assertEqual(uri, "gs://bucket/prefix/tr_img_1.jsonl")
        self.assertIn(uri, emitter.gcs_objects)
        self.assertLess(result["span_bytes"], 350)

    def test_scenario_4_bigquery_plugin_shares_trace_id_across_table_and_views(self) -> None:
        """BigQueryAgentAnalyticsPlugin records agent_events and views sharing Cloud Trace ID."""
        emitter = TelemetryEmitter(env={})
        bq = BigQueryAgentAnalyticsPlugin(project_id="proj-1", dataset_id="agent_analytics")
        runner = InstrumentedADKRunner(emitter=emitter, plugins=[bq])

        runner.run_turn(
            trace_id="ct_987",
            conversation_id="sess_1",
            prompt="Check quota",
            tool_name="lookup_quota",
            response="Quota OK",
            partition_date="2026-12-14",
        )
        self.assertEqual(len(bq.agent_events), 2)
        self.assertEqual(bq.v_llm_request[0]["trace_id"], "ct_987")
        self.assertEqual(bq.v_tool_completed[0]["trace_id"], "ct_987")
        self.assertEqual(bq.agent_events[0]["partition_date"], "2026-12-14")

    def test_scenario_5_bigquery_outage_is_non_blocking(self) -> None:
        """Agent turn finishes normally when BigQuery is unavailable; error is logged."""
        emitter = TelemetryEmitter(env={})
        bq = BigQueryAgentAnalyticsPlugin(project_id="proj-1", bq_available=False)
        runner = InstrumentedADKRunner(emitter=emitter, plugins=[bq])

        out = runner.run_turn(
            trace_id="ct_down",
            conversation_id="sess_2",
            prompt="Help",
            tool_name="search_kb",
            response="Helpful fallback answer.",
        )
        self.assertEqual(out["response"], "Helpful fallback answer.")
        self.assertEqual(len(bq.agent_events), 0)
        self.assertEqual(len(bq.logged_errors), 1)
        self.assertIn("BQ_STORAGE_WRITE_UNAVAILABLE", bq.logged_errors[0])

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end telemetry emission demo completes offline."""
        out = run_demo()
        self.assertEqual(out["text_env_issues"], [])
        self.assertEqual(out["multimodal_env_issues"], [])
        self.assertIsNone(out["partial_attr_scores"]["tool_use"])
        self.assertEqual(out["bq_shared_trace_id"], "trace_mm_001")
        self.assertEqual(out["turn2_reply_during_bq_outage"], "Billing account active.")


if __name__ == "__main__":
    unittest.main()
