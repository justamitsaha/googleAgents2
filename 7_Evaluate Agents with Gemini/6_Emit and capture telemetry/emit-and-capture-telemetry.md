# Emit and Capture Telemetry (OpenTelemetry, GCS Offload, and BigQuery Analytics)

## Purpose of This Document

This guide explains **how to instrument, emit, and capture ADK agent telemetry** so both offline evaluation and online production monitoring have complete, reliable data—why missing OpenTelemetry (OTel) attributes fail silently instead of raising errors, how to offload oversized multimodal payloads to Google Cloud Storage (GCS), and how to stream correlated analytics events into BigQuery without risking live user turns.

## What This Document Covers

- **Why OTel Signals Are Shared Ground Truth (and How They Fail Silently):** Understanding the attributes required by Gemini offline evaluation and online monitoring, and why a missing attribute yields empty metric scores instead of a runtime crash.
- **Opt-In Environment Variables (Text-Only vs. Multimodal Offload):** Enabling Cloud Trace export, capturing inference events with `EVENT_ONLY`, and offloading large attachments to `gs://` JSONL references.
- **BigQuery Agent Analytics Plugin (Second Destination):** Wiring `BigQueryAgentAnalyticsPlugin` for non-blocking Storage Write API streaming into `agent_events` and event-specific views (`v_llm_request`, `v_tool_completed`) correlated by `trace_id`.
- **Architecture & End-to-End Walkthrough:** Mapping these concepts directly to this lesson's specification, environment profile config, offline Python implementation, demo script, and Gherkin-aligned tests.
- **Local Verification & From-Scratch Adoption:** Offline test/demo commands and a practical checklist for configuring telemetry in any new ADK project.

---

## Why OTel Signals Matter—and the Silent Failure Trap

Gemini **offline evaluation** and **online monitoring** read the exact same OpenTelemetry GenAI signals. You do not maintain two separate logging formats for development and production; if your agent emits the right spans and inference events once, both systems can score response quality, tool selection, and session trajectories.

However, OpenTelemetry instrumentation is built to **fail soft** so observability bugs never crash an application. **Missing a required attribute or opt-in environment variable does not throw an error—it silently strips the signal and produces empty (`None`) metric scores.** For example, an agent that omits `gen_ai.tool.definitions` will still answer users and emit spans normally, yet every tool-use evaluation metric will return empty results.

### Required OpenTelemetry Payload

To power both session-level debugging and automated evaluation metrics, every agent turn needs two complementary signal layers:

1. **Invoke Agent Span** *(ties the trace to a specific agent and conversation session)*:
   - `gen_ai.agent.name` — identifies which agent handled the turn (must match the root agent name).
   - `gen_ai.agent.description` — documents the agent's intended role for evaluators and trace readers.
   - `gen_ai.conversation.id` — groups multiple turns and traces into a single conversation session.
2. **Inference Events** (`gen_ai.client.inference.operation.details`, inspectable in **Logs Explorer**):
   - `gen_ai.input.messages` & `gen_ai.output.messages` — required for **response-quality** metrics.
   - `gen_ai.system_instructions` — captures the prompt rules governing the model call.
   - `gen_ai.tool.definitions` — required for **tool-use** metrics (omitting this leaves tool-use scores empty even when response-quality scores succeed).

---

## Opt-In Environment Variables: Text-Only vs. Multimodal Offload

By default, agent runtimes avoid exporting full prompt and response payloads so sensitive text and large binaries do not accidentally bloat trace spans. You opt into the exact level of capture via environment variables:

### 1. Agent Runtime Export (Cloud Trace)
- `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY='true'` — enables runtime span export to Cloud Trace.

### 2. Text-Only ADK Content Capture
- `OTEL_SEMCONV_STABILITY_OPT_IN='gen_ai_latest_experimental'` — opts into the experimental GenAI OpenTelemetry semantic conventions used by Gemini evaluation.
- `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT='EVENT_ONLY'` — captures message content inside inference log events rather than embedding large text directly inside trace spans (the ADK wizard warns if this is absent). In ADK Python, this variable expects an explicit enum (`NO_CONTENT`, `EVENT_ONLY`, `SPAN_ONLY`, or `SPAN_AND_EVENT`) rather than boolean strings; `EVENT_ONLY` feeds online monitors while keeping spans compact.

### 3. Multimodal / Large Payload GCS Offload
When turns include screenshots, PDFs, or large attachments, keeping those bytes inline will exceed trace span size ceilings. Adding three upload variables instructs the telemetry hook to offload large payloads to GCS and keep only a compact `gs://` JSONL reference inside the span/event:

- `OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT='jsonl'`
- `OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK='upload'`
- `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH='gs://STORAGE_BUCKET_NAME/PATH'`

---

## BigQuery Agent Analytics Plugin (Second Destination)

Cloud Trace and Logs Explorer are ideal for inspecting individual turns, but teams also need **SQL joins across thousands of sessions, custom BI metrics, and long-term data warehouse retention**. ADK solves this by streaming raw telemetry to BigQuery as a **second destination** alongside Cloud Trace:

- **Wiring:** Import `BigQueryAgentAnalyticsPlugin` from `google.adk.plugins.bigquery_agent_analytics_plugin` and pass `plugins=[plugin]` to `InMemoryRunner` or your ADK `App` / runner (or scaffold with `agents-cli scaffold create <name> --bq-analytics` / `agents-cli scaffold enhance --bq-analytics`).
- **Schema Created on First Use:**
  - Day-partitioned `agent_events` table storing raw structured events (`llm_request`, `tool_completed`, etc.).
  - Flat SQL views per event type (such as `v_llm_request` and `v_tool_completed`) for fast querying without manual JSON unpacking.
- **Cross-Destination Correlation:** Uses the **BigQuery Storage Write API** and stamps rows with the **exact same `trace_id`** exported to Cloud Trace, allowing you to jump directly between warehouse SQL queries and Cloud Trace timelines.
- **Non-Blocking Fault Tolerance:** Streaming is strictly non-blocking. If BigQuery is unavailable or IAM permissions are missing, the plugin logs the error without failing or delaying the user's agent turn.
- **Requirements:** Install the ADK 2.x `bigquery-analytics` extra and grant the runtime identity `roles/bigquery.jobUser` *(project level)* and `roles/bigquery.dataEditor` *(dataset level)*.

---

## Architecture & End-to-End Walkthrough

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

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/otel_and_bq_telemetry.md`](specs/otel_and_bq_telemetry.md) — documents the rationale, Mermaid architecture, pinned runtime assumptions, technical contracts, and 5 Gherkin acceptance scenarios.
- **Environment Profiles Config:** [`configs/telemetry_env_profiles.json`](configs/telemetry_env_profiles.json) — stores the 3-variable `text_only_adk` profile and the 6-variable `multimodal_gcs_offload` profile.
- **Offline Telemetry & Plugin Engine:** [`otel_telemetry_emitter.py`](otel_telemetry_emitter.py)
- **End-to-End Walkthrough Demo:** [`emit_telemetry_demo.py`](emit_telemetry_demo.py)
- **Gherkin-Mapped Unit Tests:** [`tests/test_otel_telemetry_emitter.py`](tests/test_otel_telemetry_emitter.py)

### Code Walkthrough (`otel_telemetry_emitter.py`)

1. **Environment Profile Validation (`validate_otel_env`):**
   Checks `REQUIRED_TEXT_ENV` (3 variables) for text-only capture and, when `multimodal=True`, additionally enforces `REQUIRED_UPLOAD_ENV` plus a valid `gs://` `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH`, returning `"missing_or_invalid:<KEY>"` diagnostics rather than guessing.
2. **Silent Missing-Attribute Behavior (`score_metrics_from_telemetry`):**
   Inspects an `InvokeAgentSpan` and `InferenceEvent` (`gen_ai.client.inference.operation.details`). If `gen_ai.tool.definitions` is omitted while messages and `gen_ai.conversation.id` are present, `response_quality` still scores `1.0` while `tool_use` silently evaluates to `None` without raising an error.
3. **Multimodal GCS JSONL Offload (`TelemetryEmitter.emit_turn`):**
   When an `inline_attachment` exceeds `max_inline_bytes` and GCS upload env vars are active, `TelemetryEmitter` writes `{"trace_id": ..., "attachment": ...}` to `gcs_objects["<base>/<trace_id>.jsonl"]`, swaps `gen_ai.input.messages` to `"[ref:<offloaded_uri>]"`, and keeps `span_bytes` compact. Without upload env vars enabled, oversized inline payloads raise `RuntimeError`.
4. **Correlated, Non-Blocking BigQuery Streaming (`BigQueryAgentAnalyticsPlugin` & `InstrumentedADKRunner`):**
   `InstrumentedADKRunner.run_turn` emits the OTel span/event first, then invokes `plugin.stream_turn(...)` using the exact same `trace_id`. Healthy turns populate `agent_events`, `v_llm_request`, and `v_tool_completed` with matching `trace_id` and `partition_date` values. When `missing_iam_roles()` detects missing `roles/bigquery.jobUser` or `roles/bigquery.dataEditor`, or when `bq_available=False` simulates a Storage Write API outage, errors append to `logged_errors` while `run_turn` still returns the agent's normal response.

### Walkthrough Trace (`emit_telemetry_demo.py` & `tests/test_otel_telemetry_emitter.py`)

Running [`emit_telemetry_demo.py`](emit_telemetry_demo.py) exercises three realistic paths in sequence:

1. Emits a turn missing `gen_ai.tool.definitions` and observes `{"response_quality": 1.0, "tool_use": null}`.
2. Runs `trace_mm_001` with a 411-byte attachment (`max_inline_bytes=256`), offloading the payload to `gs://STORAGE_BUCKET_NAME/PATH/trace_mm_001.jsonl` (`offloaded_span_bytes: 495`) while recording 2 correlated rows in `agent_events` (`bq_shared_trace_id: "trace_mm_001"`).
3. Flips `bq_plugin.bq_available = False` on `trace_mm_002`, confirming the agent still returns `"Billing account active."` while logging `"BQ_STORAGE_WRITE_UNAVAILABLE:trace_id=trace_mm_002 dataset=support-prod.agent_analytics"`.

[`tests/test_otel_telemetry_emitter.py`](tests/test_otel_telemetry_emitter.py) maps 1-to-1 to all five Gherkin scenarios in [`specs/otel_and_bq_telemetry.md`](specs/otel_and_bq_telemetry.md) plus a smoke test for `run_demo()`.

---

## Local Verification

Run the offline unit test suite and walkthrough demo from inside this lesson directory (no GCP credentials or network calls required):

```powershell
python -m unittest discover -s tests -v
python emit_telemetry_demo.py
```

---

## Applying These Principles From Scratch in Any New Project

1. **Pin Your OTel Env Profile Early:** Set `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY='true'`, `OTEL_SEMCONV_STABILITY_OPT_IN='gen_ai_latest_experimental'`, and `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT='EVENT_ONLY'` in your runtime config—and validate them at startup so silent empty scores never surprise you.
2. **Verify All Required Span and Inference Attributes:** Confirm in a sample trace and Logs Explorer entry that `gen_ai.agent.name`, `gen_ai.agent.description`, `gen_ai.conversation.id`, `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, and `gen_ai.tool.definitions` are all populated before running Gemini evaluations.
3. **Enable GCS Offload Before Handling Media or Large Contexts:** Configure `OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT='jsonl'`, `OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK='upload'`, and a `gs://` `OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH` so large payloads stay out of trace spans.
4. **Add BigQuery Analytics as a Non-Blocking Second Sink:** Install the ADK `bigquery-analytics` extra, grant `roles/bigquery.jobUser` and `roles/bigquery.dataEditor`, and attach `BigQueryAgentAnalyticsPlugin` to your runner (`plugins=[plugin]`) so SQL analytics share `trace_id` with Cloud Trace.
5. **Test Outage Resilience Offline:** Include unit tests confirming that missing attributes, oversized attachments, missing IAM roles, and BigQuery Storage Write API outages behave deterministically and never crash live user turns.
