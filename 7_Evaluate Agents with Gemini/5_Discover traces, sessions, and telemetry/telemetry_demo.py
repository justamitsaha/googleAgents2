"""Offline demonstration of Cloud Trace setup, span/trace/session capture, and gap diagnosis."""

from __future__ import annotations

import json

from telemetry_capture import (
    DownstreamEvalDiagnostics,
    Span,
    TelemetryCollector,
    TelemetryConfig,
)


def run_demo() -> dict[str, object]:
    """Compare disabled telemetry vs. properly instrumented multi-turn session capture."""
    # 1. Uninstrumented deployment: invokes agent logic, records zero telemetry
    uninstrumented = TelemetryCollector(
        TelemetryConfig(cloud_trace_enabled=False, gcs_eval_bucket="gs://gcp-support-evals")
    )
    uninstrumented.record_turn(
        session_id="sess_untracked",
        model_input="Check quota",
        spans=[
            Span.from_dict(span_id="sp1", kind="model_call", name="gemini", duration_ms=110),
        ],
        model_response="Quota is 50%.",
    )
    uninstrumented_diag = DownstreamEvalDiagnostics(uninstrumented).diagnose_readiness()

    # 2. Properly instrumented SDK + Cloud Trace deployment
    instrumented_cfg = TelemetryConfig(
        cloud_trace_enabled=True,
        gcs_eval_bucket="gs://gcp-support-evals",
        sdk_mode=True,
        gcp_project="support-agent-prod",
        env_vars_configured=True,
        gcloud_installed=True,
    )
    collector = TelemetryCollector(instrumented_cfg)

    # Turn 1 assumes us-east1; Turn 2 recovers after user clarifies us-west1
    collector.record_turn(
        session_id="sess_cloud_01",
        model_input="Check my GPU quota.",
        spans=[
            Span.from_dict(span_id="s1", kind="model_call", name="gemini-2.5", duration_ms=180),
            Span.from_dict(
                span_id="s2",
                kind="tool_call",
                name="lookup_quota",
                duration_ms=95,
                payload={"region": "us-east1"},
            ),
        ],
        model_response="Checked us-east1 GPU quota: 4/8 allocated.",
    )
    collector.record_turn(
        session_id="sess_cloud_01",
        model_input="Sorry, check us-west1 instead.",
        spans=[
            Span.from_dict(span_id="s3", kind="model_call", name="gemini-2.5", duration_ms=160),
            Span.from_dict(
                span_id="s4",
                kind="tool_call",
                name="lookup_quota",
                duration_ms=90,
                payload={"region": "us-west1"},
            ),
        ],
        model_response="Updated: us-west1 GPU quota is 8/16 allocated.",
    )

    diag = DownstreamEvalDiagnostics(collector)
    readiness = diag.diagnose_readiness()
    eval_cycle = diag.run_downstream_cycle(
        expected_tool="lookup_quota",
        initial_param=("region", "us-east1"),
        recovered_param=("region", "us-west1"),
    )

    return {
        "uninstrumented_status": uninstrumented_diag["status"],
        "instrumented_missing_prereqs": instrumented_cfg.validate_prerequisites(),
        "readiness": readiness,
        "downstream_eval_cycle": eval_cycle,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
