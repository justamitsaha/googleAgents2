# Spec: OpenTelemetry Capture, GCS Offload, and BigQuery Plugin Sink

## 1. Background ("Why")

Both **offline Gemini evaluation** and **online production monitoring** consume the exact same OpenTelemetry (OTel) GenAI signals emitted by an agent runtime. Unlike traditional application exceptions, telemetry instrumentation is designed to fail soft—**omitting a required OTel attribute or opt-in environment variable does not crash the agent; instead, it silently strips the underlying signal and leaves downstream metric scores empty (`None`).**

Production agent telemetry also faces two practical engineering constraints that cannot be solved by basic trace spans alone:

1. **Span Size Ceilings for Multimodal Payloads:** Inlining base64 images, PDFs, or long conversation histories directly into OTel spans or log events can exceed span/payload size ceilings. Offloading oversized content to Google Cloud Storage (GCS) as JSONL objects and storing compact `gs://` references keeps spans lightweight without losing evaluation fidelity.
2. **Warehouse Analytics & Non-Blocking Resilience:** Cloud Trace and Logs Explorer excel at per-trace debugging, but cross-session SQL joins, custom metrics, and long-term retention require a structured warehouse sink. The `BigQueryAgentAnalyticsPlugin` streams structured events into BigQuery in parallel—sharing the exact `trace_id` with Cloud Trace—while remaining strictly **non-blocking** so a BigQuery outage or missing IAM role never fails a live user turn.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Env["OTel + Runtime Env Vars"] --> Agent["ADK Agent Runner"]
    Agent --> Span["Invoke Agent Span\n(gen_ai.agent.name, description, conversation.id)"]
    Agent --> Event["Inference Event: gen_ai.client.inference.operation.details\n(input/output messages, system_instructions, tool.definitions)"]
    Event -->|Text Only| CloudTrace["Cloud Trace + Logs Explorer"]
    Event -->|Large / Multimodal| GCS["GCS Bucket JSONL References\n(Under Span Size Limit)"]
    GCS --> CloudTrace
    Agent -->|"BigQueryAgentAnalyticsPlugin\nNon-Blocking Storage Write API"| BQ["BigQuery: agent_events\n+ v_llm_request / v_tool_completed"]
    CloudTrace -.->|Shared trace_id| BQ
```

---

## 3. Pinned Versions & Dependencies

This lesson's offline reference implementation models OTel validation, GCS JSONL offload, silent metric stripping, and BigQuery Agent Analytics streaming using Python's standard library so all tests and demos run deterministically without GCP credentials or network access.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `dataclasses`, `json`, `pathlib`, `unittest`, and PEP 604 union syntax `float | None`, `str | None`).
- **External Runtime Dependencies:** None (offline standard-library simulation).
- **Course Ecosystem Alignment (for live ADK / `agents-cli` projects):**
  - `google-adk` (ADK 2.x with the `bigquery-analytics` extra; `google.adk.plugins.bigquery_agent_analytics_plugin.BigQueryAgentAnalyticsPlugin`).
  - `google-agents-cli` (`agents-cli scaffold create/enhance --bq-analytics`, `agents-cli run`, `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental`).

---

## 4. Technical Design

### 4.1 Environment Profile Configuration (`configs/telemetry_env_profiles.json`)

Defines two canonical environment variable profiles:

- `text_only_adk` (3 required variables):
  - `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY`: `"true"`
  - `OTEL_SEMCONV_STABILITY_OPT_IN`: `"gen_ai_latest_experimental"`
  - `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`: `"EVENT_ONLY"`
- `multimodal_gcs_offload` (6 required variables: all 3 text-only variables plus 3 GCS upload variables):
  - `OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT`: `"jsonl"`
  - `OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK`: `"upload"`
  - `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH`: `"gs://STORAGE_BUCKET_NAME/PATH"`

### 4.2 Module Contracts & Invariants (`otel_telemetry_emitter.py`)

1. **Required Attributes & Env Validation (`validate_otel_env`):**
   - `REQUIRED_TEXT_ENV` enforces the 3 core variables in `text_only_adk`.
   - `REQUIRED_UPLOAD_ENV` enforces `OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT == "jsonl"` and `OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK == "upload"`.
   - `REQUIRED_SPAN_ATTRS`: `("gen_ai.agent.name", "gen_ai.agent.description", "gen_ai.conversation.id")`.
   - `REQUIRED_INFERENCE_ATTRS`: `("gen_ai.input.messages", "gen_ai.output.messages", "gen_ai.system_instructions", "gen_ai.tool.definitions")`.
   - `validate_otel_env(env, *, multimodal=False) -> list[str]` returns `"missing_or_invalid:<KEY>"` entries for each failing check. When `multimodal=True`, it additionally checks `REQUIRED_UPLOAD_ENV` and requires `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH` to start with `"gs://"` with `len(base_path) > 5`.

2. **OTel Span & Event Models (`InvokeAgentSpan`, `InferenceEvent`):**
   - `InvokeAgentSpan(trace_id, attributes)` is a frozen dataclass representing the invoke-agent span tying the trace to an agent and conversation session.
   - `InferenceEvent(event_name, attributes)` is a frozen dataclass representing `gen_ai.client.inference.operation.details` payloads logged for evaluation and Logs Explorer inspection.

3. **GCS Multimodal Offload Handler (`TelemetryEmitter`):**
   - `TelemetryEmitter(env, max_inline_bytes=512)` models the multimodal offload handler (referenced as `MultimodalOffloadHandler` in Scenario 3) with in-memory `gcs_objects`, `spans`, and `events` stores.
   - `emit_turn(trace_id, span_attrs, inference_attrs, inline_attachment="")` checks `len(inline_attachment.encode("utf-8")) > self.max_inline_bytes`:
     - When GCS offload is configured (`OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT == "jsonl"`, `OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK == "upload"`, and `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH` starting with `"gs://"`), writes JSON `{"trace_id": trace_id, "attachment": inline_attachment}` to `gcs_objects[f"{base}/{trace_id}.jsonl"]` and replaces `payload_attrs["gen_ai.input.messages"]` with `f"[ref:{offloaded_uri}]"`.
     - When oversized and GCS offload is not enabled, raises `RuntimeError`.
   - Computes serialized `span_bytes` over `{"span": span.attributes, "event": event.attributes}` and returns `{"trace_id", "span_bytes", "offloaded_uri"}`.

4. **Silent Missing-Attribute Scoring (`score_metrics_from_telemetry`):**
   - Evaluates `has_session` (`gen_ai.conversation.id`), `has_messages` (`gen_ai.input.messages` and `gen_ai.output.messages`), and `has_tools` (`gen_ai.tool.definitions`).
   - Returns `response_quality = 1.0` if `has_session and has_messages` else `None`.
   - Returns `tool_use = 1.0` if `has_session and has_tools and has_messages` else `None`.
   - Never raises on missing attributes—silently returning `None` for affected metrics.

5. **BigQuery Analytics Sink & Runner (`BigQueryAgentAnalyticsPlugin`, `InstrumentedADKRunner`):**
   - `REQUIRED_BQ_ROLES`: `("roles/bigquery.jobUser", "roles/bigquery.dataEditor")`.
   - `BigQueryAgentAnalyticsPlugin(project_id, dataset_id="agent_analytics", granted_roles=REQUIRED_BQ_ROLES, bq_available=True)` records `agent_events`, `v_llm_request`, `v_tool_completed`, and `logged_errors`.
   - `stream_turn(trace_id, partition_date, prompt, tool_name, response)` is strictly **non-blocking**: missing IAM roles append `"IAM_PERMISSION_ERROR:..."` and return; `bq_available=False` appends `"BQ_STORAGE_WRITE_UNAVAILABLE:trace_id=... dataset=..."` and returns; healthy writes append correlated `llm_request` and `tool_completed` rows sharing `trace_id` and `partition_date` into `agent_events` and the respective flat views.
   - `InstrumentedADKRunner.run_turn(...)` emits the OTel span/event first via `TelemetryEmitter`, streams each configured plugin with the same `trace_id`, and always returns the agent's `response` dictionary.

---

## 5. Gherkin Scenarios

```gherkin
Feature: OpenTelemetry Signal Emission, GCS Offload, and BigQuery Analytics Streaming

  Scenario: OTel environment validation separates text-only capture from multimodal offload
    Given runtime and OTel env configs with and without GCS upload settings
    When validating environment configs for text-only vs multimodal deployments
    Then text-only requires the 3 core variables while multimodal enforces all 6 upload variables

  Scenario: Missing OTel attributes fail silently and strip downstream metric scores
    Given an inference event missing gen_ai.tool.definitions
    When emitting telemetry and running tool-use vs response-quality metrics
    Then emission succeeds without raising an error but tool-use metric scores come back empty

  Scenario: Large multimodal payloads offload to GCS keeping trace spans within size limits
    Given an agent turn containing large image/document payloads and valid GCS offload env vars
    When emitting telemetry through MultimodalOffloadHandler
    Then payloads write to gs:// JSONL references and spans stay under the byte size ceiling

  Scenario: BigQueryAgentAnalyticsPlugin streams correlated trace_id rows to agent_events and views
    Given an ADK runner wired with BigQueryAgentAnalyticsPlugin and valid IAM roles
    When executing an agent turn
    Then agent_events, v_llm_request, and v_tool_completed record rows sharing the Cloud Trace ID

  Scenario: BigQuery outage logs non-blocking errors without failing the agent turn
    Given BigQuery Storage Write API simulated as unavailable
    When the agent executes a user turn
    Then the agent still returns its normal response while the plugin logs a non-fatal write error
```
