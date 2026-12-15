"""Offline models for OTel signal emission, GCS offload, and BigQuery Agent Analytics."""

from __future__ import annotations

from dataclasses import dataclass, field
import json


REQUIRED_TEXT_ENV: dict[str, str] = {
    "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
    "OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental",
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "EVENT_ONLY",
}

REQUIRED_UPLOAD_ENV: dict[str, str] = {
    "OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT": "jsonl",
    "OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK": "upload",
}

REQUIRED_SPAN_ATTRS: tuple[str, ...] = (
    "gen_ai.agent.name",
    "gen_ai.agent.description",
    "gen_ai.conversation.id",
)

REQUIRED_INFERENCE_ATTRS: tuple[str, ...] = (
    "gen_ai.input.messages",
    "gen_ai.output.messages",
    "gen_ai.system_instructions",
    "gen_ai.tool.definitions",
)


def validate_otel_env(env: dict[str, str], *, multimodal: bool = False) -> list[str]:
    """Validate required OTel capture and optional GCS offload environment variables."""
    issues: list[str] = []
    for key, expected in REQUIRED_TEXT_ENV.items():
        if env.get(key) != expected:
            issues.append(f"missing_or_invalid:{key}")

    if multimodal:
        for key, expected in REQUIRED_UPLOAD_ENV.items():
            if env.get(key) != expected:
                issues.append(f"missing_or_invalid:{key}")
        base_path = env.get("OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH", "")
        if not base_path.startswith("gs://") or len(base_path) <= 5:
            issues.append("missing_or_invalid:OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH")

    return issues


@dataclass(frozen=True)
class InvokeAgentSpan:
    """Invoke agent span attributes identifying agent and conversation."""

    trace_id: str
    attributes: dict[str, str]


@dataclass(frozen=True)
class InferenceEvent:
    """gen_ai.client.inference.operation.details payload recorded to Logs Explorer / Trace."""

    event_name: str
    attributes: dict[str, object]


class TelemetryEmitter:
    """Handles content offload (GCS JSONL) and silent missing-attribute metric behavior."""

    def __init__(self, *, env: dict[str, str], max_inline_bytes: int = 512) -> None:
        self.env = env
        self.max_inline_bytes = max_inline_bytes
        self.gcs_objects: dict[str, str] = {}
        self.spans: list[InvokeAgentSpan] = []
        self.events: list[InferenceEvent] = []

    def emit_turn(
        self,
        *,
        trace_id: str,
        span_attrs: dict[str, str],
        inference_attrs: dict[str, object],
        inline_attachment: str = "",
    ) -> dict[str, object]:
        """Emit invoke span and inference event, offloading oversized payloads when enabled."""
        payload_attrs = dict(inference_attrs)
        offloaded_uri: str | None = None

        if inline_attachment:
            raw_bytes = len(inline_attachment.encode("utf-8"))
            if raw_bytes > self.max_inline_bytes:
                if (
                    self.env.get("OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT") == "jsonl"
                    and self.env.get("OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK") == "upload"
                    and self.env.get("OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH", "").startswith("gs://")
                ):
                    base = self.env["OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH"].rstrip("/")
                    offloaded_uri = f"{base}/{trace_id}.jsonl"
                    self.gcs_objects[offloaded_uri] = json.dumps(
                        {"trace_id": trace_id, "attachment": inline_attachment}
                    )
                    payload_attrs["gen_ai.input.messages"] = f"[ref:{offloaded_uri}]"
                else:
                    raise RuntimeError(
                        f"Span payload ({raw_bytes}B) exceeds max_inline_bytes ({self.max_inline_bytes}B); enable GCS offload."
                    )

        span = InvokeAgentSpan(trace_id=trace_id, attributes=dict(span_attrs))
        event = InferenceEvent(
            event_name="gen_ai.client.inference.operation.details",
            attributes=payload_attrs,
        )
        self.spans.append(span)
        self.events.append(event)

        span_bytes = len(json.dumps({"span": span.attributes, "event": event.attributes}).encode("utf-8"))
        return {
            "trace_id": trace_id,
            "span_bytes": span_bytes,
            "offloaded_uri": offloaded_uri,
        }


def score_metrics_from_telemetry(
    span: InvokeAgentSpan,
    event: InferenceEvent,
) -> dict[str, float | None]:
    """Compute response-quality and tool-use metrics; missing attrs silently yield None."""
    has_session = bool(span.attributes.get("gen_ai.conversation.id"))
    has_messages = bool(event.attributes.get("gen_ai.input.messages")) and bool(
        event.attributes.get("gen_ai.output.messages")
    )
    has_tools = bool(event.attributes.get("gen_ai.tool.definitions"))

    response_quality = 1.0 if (has_session and has_messages) else None
    tool_use = 1.0 if (has_session and has_tools and has_messages) else None
    return {
        "response_quality": response_quality,
        "tool_use": tool_use,
    }


REQUIRED_BQ_ROLES: tuple[str, ...] = (
    "roles/bigquery.jobUser",
    "roles/bigquery.dataEditor",
)


@dataclass
class BigQueryAgentAnalyticsPlugin:
    """Offline model of google.adk.plugins.bigquery_agent_analytics_plugin."""

    project_id: str
    dataset_id: str = "agent_analytics"
    granted_roles: tuple[str, ...] = REQUIRED_BQ_ROLES
    bq_available: bool = True
    agent_events: list[dict[str, object]] = field(default_factory=list)
    v_llm_request: list[dict[str, object]] = field(default_factory=list)
    v_tool_completed: list[dict[str, object]] = field(default_factory=list)
    logged_errors: list[str] = field(default_factory=list)

    def missing_iam_roles(self) -> list[str]:
        return [role for role in REQUIRED_BQ_ROLES if role not in self.granted_roles]

    def stream_turn(
        self,
        *,
        trace_id: str,
        partition_date: str,
        prompt: str,
        tool_name: str,
        response: str,
    ) -> None:
        """Stream events via Storage Write API without ever failing the agent turn."""
        missing = self.missing_iam_roles()
        if missing:
            self.logged_errors.append(f"IAM_PERMISSION_ERROR:{missing}")
            return
        if not self.bq_available:
            self.logged_errors.append(
                f"BQ_STORAGE_WRITE_UNAVAILABLE:trace_id={trace_id} dataset={self.project_id}.{self.dataset_id}"
            )
            return

        llm_row = {
            "partition_date": partition_date,
            "trace_id": trace_id,
            "event_type": "llm_request",
            "prompt": prompt,
            "response": response,
        }
        tool_row = {
            "partition_date": partition_date,
            "trace_id": trace_id,
            "event_type": "tool_completed",
            "tool_name": tool_name,
        }
        self.agent_events.extend([llm_row, tool_row])
        self.v_llm_request.append(llm_row)
        self.v_tool_completed.append(tool_row)


class InstrumentedADKRunner:
    """Minimal offline runner coordinating Cloud Trace emission and non-blocking plugins."""

    def __init__(
        self,
        *,
        emitter: TelemetryEmitter,
        plugins: list[BigQueryAgentAnalyticsPlugin] | None = None,
    ) -> None:
        self.emitter = emitter
        self.plugins = plugins or []

    def run_turn(
        self,
        *,
        trace_id: str,
        conversation_id: str,
        prompt: str,
        tool_name: str,
        response: str,
        partition_date: str = "2026-12-14",
        inline_attachment: str = "",
    ) -> dict[str, object]:
        emit_info = self.emitter.emit_turn(
            trace_id=trace_id,
            span_attrs={
                "gen_ai.agent.name": "gcp_support_agent",
                "gen_ai.agent.description": "Triages Google Cloud support requests",
                "gen_ai.conversation.id": conversation_id,
            },
            inference_attrs={
                "gen_ai.input.messages": [{"role": "user", "content": prompt}],
                "gen_ai.output.messages": [{"role": "assistant", "content": response}],
                "gen_ai.system_instructions": "Verify quota and escalate P1 incidents.",
                "gen_ai.tool.definitions": [{"name": tool_name}],
            },
            inline_attachment=inline_attachment,
        )

        for plugin in self.plugins:
            plugin.stream_turn(
                trace_id=trace_id,
                partition_date=partition_date,
                prompt=prompt,
                tool_name=tool_name,
                response=response,
            )

        return {
            "response": response,
            "trace_id": trace_id,
            "span_bytes": emit_info["span_bytes"],
            "offloaded_uri": emit_info["offloaded_uri"],
        }
