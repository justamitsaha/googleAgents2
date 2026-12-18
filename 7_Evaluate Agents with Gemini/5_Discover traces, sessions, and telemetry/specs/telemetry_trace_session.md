# Spec: Telemetry Capture, Spans, Traces, and Sessions

## 1. Background ("Why")
- **Purpose**: Define the three-level telemetry hierarchy (`Span` -> `Trace` -> `Session`), enforce one-time capture prerequisites for Console and Gemini SDK deployments, and ensure downstream evaluation stages consume only recorded telemetry while distinguishing capture failures from passing scores.
- **Why three nested telemetry levels matter**:
  - **Spans** isolate individual timed operations (`model_call` or `tool_call`) for latency and payload inspection.
  - **Traces** freeze an entire single-turn agent invocation into an immutable ordered sequence of spans, enabling deterministic single-turn path and tool-parameter checks.
  - **Sessions** group ordered traces across turns (`Turn 1 -> Turn 2 -> ...`), enabling cross-turn emergent checks such as context retention and assumption recovery.
- **Why telemetry prerequisites and gap diagnostics must sit outside the LLM**:
  - Every Quality Flywheel stage (offline evaluation, issue clustering, and scheduled online monitoring) reads **recorded telemetry**, never ephemeral live calls.
  - If Cloud Trace is disabled or misconfigured, downstream evaluation sees `0` sessions and `0` invocations. Without an explicit deterministic check, an empty run can look like "0 failures"; surfacing `TELEMETRY_GAP` guarantees capture failures are never mistaken for a clean pass.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies
| Dependency | Version | Purpose |
|---|---|---|
| Python | `>=3.11` | Standard library offline runtime (`dataclasses`, `typing`, `json`, `unittest`) |
| `google-adk` | `==2.16.0` | Target ADK 2.0 agent runtime instrumented for Cloud Trace export |
| `google-agents-cli` | `==1.18.0` | Lifecycle CLI and `google-agents-cli-observability` skill conventions |

> **Offline execution note:** [`telemetry_capture.py`](../telemetry_capture.py), [`telemetry_demo.py`](../telemetry_demo.py), and [`tests/test_telemetry_capture.py`](../tests/test_telemetry_capture.py) use only the Python standard library so all scenarios execute deterministically offline with zero network calls or cloud credentials.

## 4. Technical Design

### Data Models (`telemetry_capture.py`)
1. **`Span`** (`@dataclass(frozen=True)`):
   - Fields: `span_id: str`, `kind: Literal["model_call", "tool_call"]`, `name: str`, `duration_ms: int`, `payload: tuple[tuple[str, str], ...] = ()`.
   - `Span.from_dict(*, span_id, kind, name, duration_ms, payload=None) -> Span` converts an optional `dict[str, str]` into a sorted immutable tuple of `(key, value)` pairs.
2. **`Trace`** (`@dataclass(frozen=True)`):
   - Fields: `trace_id: str`, `turn_number: int`, `model_input: str`, `spans: tuple[Span, ...]`, `model_response: str`.
   - Frozen so recorded invocation spans and responses cannot be mutated post-capture (`FrozenInstanceError` on mutation).
3. **`Session`** (`@dataclass`):
   - Fields: `session_id: str`, `_traces: list[Trace]`.
   - `append_trace(trace: Trace) -> None` appends a turn trace in order; `.traces` property returns `tuple[Trace, ...]`.
4. **`TelemetryConfig`** (`@dataclass(frozen=True)`):
   - Fields: `cloud_trace_enabled: bool`, `gcs_eval_bucket: str`, `sdk_mode: bool = False`, `gcp_project: str = ""`, `env_vars_configured: bool = False`, `gcloud_installed: bool = False`.
   - `validate_prerequisites() -> list[str]` returns missing requirement codes (empty list `[]` means valid):
     - `"cloud_trace_disabled"` when `not self.cloud_trace_enabled`.
     - `"invalid_or_missing_gcs_bucket"` when `not self.gcs_eval_bucket.startswith("gs://")` or `len(self.gcs_eval_bucket) <= 5`.
     - When `self.sdk_mode` is `True`: `"sdk_env_vars_not_configured"` (`not env_vars_configured`), `"gcloud_cli_not_installed"` (`not gcloud_installed`), and `"missing_gcp_project_access"` (`not gcp_project.strip()`).

### Collector, Grading Helpers & Diagnostics
1. **`TelemetryCollector(config: TelemetryConfig)`**:
   - `record_turn(*, session_id, model_input, spans, model_response) -> Trace | None`: returns `None` immediately when `not self.config.cloud_trace_enabled`. Otherwise creates/looks up `Session`, assigns 1-based `turn_num = len(session.traces) + 1` and `trace_id = f"{session_id}_t{turn_num}"`, builds a frozen `Trace`, appends it, and returns it.
   - `dashboard_counts() -> dict[str, int]`: returns `{"sessions": <count>, "invocations": <total_traces>}`.
   - `recorded_sessions() -> tuple[Session, ...]`: exposes captured sessions for downstream evaluation, clustering, and monitoring.
2. **Trace vs. Session Graders**:
   - `grade_trace_tool_call(trace: Trace, expected_tool: str, expected_param: tuple[str, str]) -> bool`: inspects single-turn `tool_call` spans matching `expected_tool` and checks whether `expected_param` is in `span.payload`.
   - `grade_session_assumption_recovery(session: Session, *, initial_param: tuple[str, str], recovered_param: tuple[str, str]) -> bool`: requires `len(session.traces) >= 2`, checks `initial_param` appears in Turn 1 `tool_call` span payloads and `recovered_param` appears in Turn 2+ `tool_call` span payloads.
3. **`DownstreamEvalDiagnostics(collector: TelemetryCollector)`**:
   - `diagnose_readiness() -> dict[str, object]`: computes `dashboard_counts()` and `validate_prerequisites()`. Returns `status="TELEMETRY_GAP"` when `counts["invocations"] == 0`, otherwise `status="READY"`.
   - `run_downstream_cycle(*, expected_tool, initial_param, recovered_param) -> dict[str, object]`: returns `status="TELEMETRY_GAP"`, `scored_traces=0`, `scored_sessions=0`, `issue_clusters={}` when no sessions exist. Otherwise grades every recorded trace and session, clusters traces missing `recovered_param` under `"unrecovered_tool_param"`, and returns `status="EVALUATED"`, `scored_traces`, `trace_target_matches`, `scored_sessions`, `session_recovery_rate`, and `issue_clusters`.

## 5. Gherkin Scenarios

```gherkin
Feature: Agent Instrumentation, Spans, Traces, Sessions, and Telemetry Diagnostics

  Scenario: Trace vs Session scope separates single-turn path checks from cross-turn recovery
    Given a multi-turn Session where Turn 1 assumes region 'us-east1' and Turn 2 recovers after user clarifies 'us-west1'
    When Trace-level grading inspects Turn 2 tool parameters while Session-level grading inspects cross-turn assumption recovery
    Then Trace grading scores the single-turn tool call while Session grading evaluates cross-turn recovery

  Scenario: One-time capture prerequisites enforce Cloud Trace, GCS bucket, and SDK setup
    Given TelemetryConfig instances missing Cloud Trace, GCS bucket URI, or SDK project credentials
    When calling validate_prerequisites
    Then missing requirements are explicitly flagged while complete configs pass validation

  Scenario: Disabled Cloud Trace produces empty evaluation state flagged as a telemetry gap
    Given a TelemetryCollector with Cloud Trace disabled across agent invocations
    When diagnosing evaluation readiness and downstream scores
    Then 0 traces are recorded and diagnostics report TELEMETRY_GAP rather than a passing status

  Scenario: Enabled telemetry builds immutable Trace objects from timed model and tool Spans
    Given an instrumented Turn producing a model_call Span and a tool_call Span
    When recording the turn into TelemetryCollector
    Then the resulting Trace is frozen with ordered spans and added cleanly to its parent Session

  Scenario: Downstream offline experiments, clustering, and monitors depend strictly on recorded traces
    Given recorded sessions captured in TelemetryCollector
    When running offline evaluation, issue clustering, and sampled online monitoring
    Then all three consume only recorded traces and match captured Dashboard session and invocation counts
```
