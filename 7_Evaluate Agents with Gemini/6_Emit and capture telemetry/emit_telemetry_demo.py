"""Offline demo of OTel capture, silent missing-attr trap, GCS offload, and BQ plugin."""

from __future__ import annotations

import json
from pathlib import Path

from otel_telemetry_emitter import (
    BigQueryAgentAnalyticsPlugin,
    InferenceEvent,
    InstrumentedADKRunner,
    InvokeAgentSpan,
    TelemetryEmitter,
    score_metrics_from_telemetry,
    validate_otel_env,
)


def run_demo() -> dict[str, object]:
    """Load env profiles and demonstrate dual-destination telemetry and silent traps."""
    profiles = json.loads(
        (Path(__file__).parent / "configs" / "telemetry_env_profiles.json").read_text(encoding="utf-8")
    )
    text_env = profiles["text_only_adk"]
    mm_env = profiles["multimodal_gcs_offload"]

    # 1. Silent failure when gen_ai.tool.definitions is omitted
    partial_span = InvokeAgentSpan(
        trace_id="trace_partial",
        attributes={"gen_ai.agent.name": "gcp_support_agent", "gen_ai.conversation.id": "c0"},
    )
    partial_event = InferenceEvent(
        event_name="gen_ai.client.inference.operation.details",
        attributes={
            "gen_ai.input.messages": ["Help"],
            "gen_ai.output.messages": ["Sure"],
        },
    )
    partial_scores = score_metrics_from_telemetry(partial_span, partial_event)

    # 2. Multimodal GCS offload + healthy BigQuery Analytics plugin streaming
    emitter = TelemetryEmitter(env=mm_env, max_inline_bytes=256)
    bq_plugin = BigQueryAgentAnalyticsPlugin(project_id="support-prod", dataset_id="agent_analytics")
    runner = InstrumentedADKRunner(emitter=emitter, plugins=[bq_plugin])

    turn1 = runner.run_turn(
        trace_id="trace_mm_001",
        conversation_id="sess_900",
        prompt="Inspect attached architecture screenshot",
        tool_name="inspect_diagram",
        response="Analyzed screenshot and verified VPC peering.",
        inline_attachment="PNG_BASE64_" + ("A" * 400),
    )

    # 3. Simulate BigQuery downtime -> turn still succeeds non-blocking
    bq_plugin.bq_available = False
    turn2 = runner.run_turn(
        trace_id="trace_mm_002",
        conversation_id="sess_900",
        prompt="Check billing status",
        tool_name="lookup_billing",
        response="Billing account active.",
    )

    return {
        "text_env_issues": validate_otel_env(text_env, multimodal=False),
        "multimodal_env_issues": validate_otel_env(mm_env, multimodal=True),
        "partial_attr_scores": partial_scores,
        "offloaded_uri": turn1["offloaded_uri"],
        "offloaded_span_bytes": turn1["span_bytes"],
        "bq_agent_events_count": len(bq_plugin.agent_events),
        "bq_shared_trace_id": bq_plugin.v_tool_completed[0]["trace_id"],
        "turn2_reply_during_bq_outage": turn2["response"],
        "bq_logged_errors": bq_plugin.logged_errors,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
