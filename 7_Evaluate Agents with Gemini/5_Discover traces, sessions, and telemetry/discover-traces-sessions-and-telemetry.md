# Discover Traces, Sessions, and Telemetry

## Purpose of This Document

Evaluating an AI agent requires more than checking its final text output—you need recorded visibility into every model call, tool invocation, and turn boundary the agent executed. If telemetry capture is not configured first, every downstream evaluation tool (offline experiments, issue clustering, and online monitoring) runs blind and reports empty results.

**The purpose of this document** is to explain *why* Gemini agent evaluation organizes recorded behavior into **spans, traces, and sessions**, *what* one-time telemetry prerequisites must be satisfied per agent, *how* to diagnose empty evaluation dashboards as a **telemetry gap** rather than a passing result, and *how* those concepts map directly to the working Python module and offline tests in this lesson folder.

## What This Document Covers

- **Spans, Traces, and Sessions:** Why recorded behavior splits into three nested levels, and what each level lets you evaluate.
- **One-Time Capture Prerequisites (Console & Gemini SDK):** The Cloud Trace, Cloud Storage (`gs://...`), and SDK environment requirements that unlock telemetry capture.
- **Telemetry as the Fuel for the Quality Flywheel & Empty-Result Diagnostics:** Why every evaluation stage reads recorded traces (never live ephemeral calls) and why `0` scores indicate a capture failure (`TELEMETRY_GAP`), not a clean pass.
- **Architecture & End-to-End Walkthrough:** How the concepts map 1-to-1 to [`specs/telemetry_trace_session.md`](specs/telemetry_trace_session.md), [`telemetry_capture.py`](telemetry_capture.py), [`telemetry_demo.py`](telemetry_demo.py), and [`tests/test_telemetry_capture.py`](tests/test_telemetry_capture.py).
- **Local Verification:** Exact offline commands to run the unit tests and demo script.
- **Applying These Principles From Scratch in Any New Project:** A practical checklist for wiring trace capture, prerequisite checks, and telemetry-gap diagnostics in any new agent project.

---

## 1. Spans, Traces, and Sessions: The Three Nested Levels of Agent Behavior

When an agent handles a user request, multiple internal steps happen inside a single turn, and multiple turns happen across a conversation. Grading only the final string collapses all of that structure. Instead, recorded telemetry splits agent behavior into **three nested levels** that determine *what* your metrics can measure:

| Unit | Scope | Contents | When to Evaluate |
|---|---|---|---|
| **Span** | Single timed operation | One `model_call` or `tool_call` latency & payload | Granular latency / step profiling |
| **Trace** | One agent invocation (single turn) | Immutable ordered spans: model inputs, tool calls, response | **Single-turn path** checks (e.g., right tool selected) |
| **Session** | Whole multi-turn conversation | Ordered sequence of Traces (`Turn 1 -> Turn 2 -> ...`) | **Cross-turn emergent** checks (context retention, error recovery) |

### Why Separating Trace Scope From Session Scope Matters

Consider a multi-turn Google Cloud Support session where a user asks to check GPU quota:
- **Turn 1:** The agent assumes `region="us-east1"` and calls `lookup_quota(region="us-east1")`.
- **Turn 2:** The user clarifies *"Sorry, check us-west1 instead"*, and the agent recovers by calling `lookup_quota(region="us-west1")`.

A **trace-level check** inspects a single turn in isolation—for example, confirming Turn 2 selected `lookup_quota` with `("region", "us-west1")`. By contrast, a **session-level check** inspects the ordered sequence of traces (`Turn 1 -> Turn 2`) to verify **cross-turn emergent behavior** such as context retention or assumption recovery (did the agent shift from `us-east1` in Turn 1 to `us-west1` in Turn 2?).

Because each `Trace` is captured as an **immutable** record of ordered spans, downstream graders evaluate exact runtime behavior rather than mutable post-hoc state.

---

## 2. One-Time Capture Prerequisites (Console & Gemini SDK)

Evaluation does not instrument your agent automatically on its own—you complete a **one-time capture setup per agent** so runtime invocations actually emit and store spans:

1. **Cloud Trace enabled on the deployed agent runtime:**
   - Cloud Trace is the underlying telemetry source from which the evaluation platform reads spans and turns.
   - In ADK/Agent Runtime workflows managed with `agents-cli`, trace export requires Cloud Trace / Telemetry APIs enabled, `roles/cloudtrace.agent` on the runtime identity, and cloud export enabled (for example `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY=true` on Agent Runtime or `--otel-to-cloud` during local ADK playground runs).
2. **Cloud Storage bucket (`gs://...`) configured for evaluation outputs:**
   - Stores evaluation artifacts and output payloads *(the Google Cloud console pre-fills this bucket after first entry)*.
3. **SDK additions *(when using the Gemini platform SDK)*:**
   - Required environment variables configured.
   - `gcloud` CLI installed and authenticated.
   - Valid GCP Project access configured.

Validating these prerequisites deterministically *before* running evaluations prevents silent export failures—a critical safeguard because OpenTelemetry/Cloud Trace exporters fail silently when unconfigured.

---

## 3. Why Telemetry Fuels Everything & Empty-Result Diagnostics

Every stage of the **Quality Flywheel** operates on **recorded telemetry**, never on live, ephemeral calls:

- **Scenario simulation** runs against a registered agent so its turns are captured as telemetry.
- **Offline evaluation and issue clustering** read recorded traces and trace verdicts to group recurring root causes.
- **Online monitoring** samples recorded production traces on a schedule.

### The Empty-Result Diagnostic Rule

Because downstream evaluators only inspect what was recorded, **an empty evaluation result (`0` scores or `0` session/invocation counts on the Dashboard) always indicates a telemetry gap (Cloud Trace disabled or uncaptured)—never a clean pass.**

Treating `0` recorded invocations as `TELEMETRY_GAP` rather than `"0 errors"` protects teams from shipping an unmonitored agent under the false impression that evaluation passed.

---

## Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Config["TelemetryConfig\n(Cloud Trace + GCS Bucket + Optional SDK Env)"] -->|"Validates Setup"| Agent["Instrumented Agent Runtime"]
    Agent -->|"Disabled Cloud Trace"| Empty["0 Recorded Spans/Traces\n-> TELEMETRY_GAP Alert"]
    Agent -->|"Enabled Cloud Trace"| Spans["Timed Spans\n(model_call / tool_call)"]
    Spans --> Trace["Immutable Trace\n(Single Turn)"]
    Trace --> Session["Multi-Turn Session\n(Turn 1..N)"]

    Trace -->|"Trace-Level Eval"| SingleCheck["Single Tool / Path Check"]
    Session -->|"Session-Level Eval"| MultiCheck["Context Retention / Assumption Recovery"]
    Session -->|"Recorded Telemetry"| Flywheel["Offline Eval / Online Monitor / Issue Clusters"]
```

### Lesson Artifacts

| Artifact | Purpose |
|---|---|
| [`specs/telemetry_trace_session.md`](specs/telemetry_trace_session.md) | 5-section SDD specification: Background ("Why"), Visual Architecture, Pinned Versions, Technical Design contracts, and 5 Gherkin acceptance scenarios. |
| [`telemetry_capture.py`](telemetry_capture.py) | Offline standard-library models for `Span`, `Trace`, `Session`, `TelemetryConfig`, `TelemetryCollector`, trace/session graders, and `DownstreamEvalDiagnostics`. |
| [`telemetry_demo.py`](telemetry_demo.py) | Executable walkthrough contrasting an uninstrumented deployment (`TELEMETRY_GAP`) against an instrumented two-turn SDK session (`READY` -> `EVALUATED`). |
| [`tests/test_telemetry_capture.py`](tests/test_telemetry_capture.py) | `unittest` suite mapping 1-to-1 to all 5 Gherkin scenarios plus `test_demo_runs_cleanly`. |

### How the Code Maps to Every Concept

1. **Nested, Immutable Data Hierarchy ([`telemetry_capture.py`](telemetry_capture.py)):**
   - `Span` (`@dataclass(frozen=True)`) records a single `model_call` or `tool_call` with `span_id`, `name`, `duration_ms`, and an immutable `payload` tuple built via `Span.from_dict()`.
   - `Trace` (`@dataclass(frozen=True)`) freezes one turn's `trace_id` (`<session_id>_t<turn_number>`), `turn_number`, `model_input`, ordered `spans: tuple[Span, ...]`, and `model_response`. Attempting to mutate a `Trace` raises `FrozenInstanceError`.
   - `Session` groups ordered `Trace` instances via `append_trace()` and exposes them as an immutable tuple via `.traces`.
2. **One-Time Prerequisite Gate (`TelemetryConfig.validate_prerequisites`):**
   - Verifies `cloud_trace_enabled`, checks that `gcs_eval_bucket` starts with `"gs://"` and has a bucket name (`len > 5`), and when `sdk_mode=True`, enforces `env_vars_configured`, `gcloud_installed`, and non-empty `gcp_project`.
   - Returns an empty list `[]` when ready, or exact gap identifiers (`"cloud_trace_disabled"`, `"invalid_or_missing_gcs_bucket"`, `"sdk_env_vars_not_configured"`, `"gcloud_cli_not_installed"`, `"missing_gcp_project_access"`).
3. **Trace-Level vs. Session-Level Grading:**
   - `grade_trace_tool_call(trace, expected_tool, expected_param)` inspects a single turn's `tool_call` span and parameter pair.
   - `grade_session_assumption_recovery(session, initial_param=..., recovered_param=...)` requires at least 2 turns and checks that `initial_param` appeared in Turn 1 while `recovered_param` appeared in Turn 2+.
4. **Telemetry Gap Detection & Downstream Consumption (`TelemetryCollector` + `DownstreamEvalDiagnostics`):**
   - When `cloud_trace_enabled` is `False`, `TelemetryCollector.record_turn()` returns `None`, `dashboard_counts()` stays `{"sessions": 0, "invocations": 0}`, and both `diagnose_readiness()` and `run_downstream_cycle()` return `status="TELEMETRY_GAP"`.
   - When enabled, `run_downstream_cycle()` reads `collector.recorded_sessions()` to compute `scored_traces`, `trace_target_matches`, `scored_sessions`, `session_recovery_rate`, and `issue_clusters` (grouping Turn 1 traces missing the target parameter under `"unrecovered_tool_param"`).
5. **End-to-End Demo ([`telemetry_demo.py`](telemetry_demo.py)):**
   - Demonstrates an uninstrumented collector returning `uninstrumented_status: "TELEMETRY_GAP"`, followed by an instrumented two-turn `lookup_quota` session (`us-east1` -> `us-west1`) reaching `readiness.status: "READY"` (`sessions: 1`, `invocations: 2`) and `downstream_eval_cycle.status: "EVALUATED"` (`session_recovery_rate: 1.0`, `issue_clusters: {"unrecovered_tool_param": ["sess_cloud_01_t1"]}`).

---

## Local Verification

Run the offline unit test suite and demo script directly from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python telemetry_demo.py
```

- `unittest` executes **6 tests** in [`tests/test_telemetry_capture.py`](tests/test_telemetry_capture.py) (the 5 Gherkin scenario tests plus `test_demo_runs_cleanly`) completely offline with zero network calls or GCP credentials.
- `telemetry_demo.py` prints a JSON report comparing `uninstrumented_status` (`"TELEMETRY_GAP"`) against an instrumented two-turn session (`readiness.status: "READY"`, `downstream_eval_cycle.session_recovery_rate: 1.0`).

---

## Applying These Principles From Scratch in Any New Project

1. **Enable Cloud Trace and set up the GCS bucket first:** Before writing evaluation cases or monitors, verify Cloud Trace export on your agent runtime (and `gcloud` + project/env vars when using the SDK) and confirm a target `gs://...` bucket exists for evaluation outputs.
2. **Send a marked request and verify the trace tree:** Send a uniquely marked prompt to your local or deployed entrypoint and inspect Trace Explorer to verify `service.name` is set, model and tool spans nest under one root turn trace, and turn traces group under a session ID.
3. **Model immutable `Span`, `Trace`, and `Session` records:** Keep spans and turn traces read-only once captured so single-turn graders (`Trace`) and multi-turn graders (`Session`) operate on exact runtime evidence.
4. **Separate single-turn metrics from multi-turn metrics:** Use trace-level checks for single-invocation tool choice and parameters, and session-level checks for context retention, user-correction recovery, and conversation flow.
5. **Fail closed on empty dashboards (`TELEMETRY_GAP`):** Add a deterministic readiness check in CI and monitoring scripts that rejects `0` recorded sessions or invocations as a telemetry capture failure instead of reporting a pass.
