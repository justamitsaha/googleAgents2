# Spec: Bulk Wizard & Ad-Hoc Session Offline Evaluation

## 1. Background ("Why")

- **Purpose**: Provide deterministic, offline evaluation workflows over **captured telemetry** (`Traces` and `Sessions`) so engineering teams can audit historical agent behavior across two distinct modes:
  1. **Bulk Offline Experiments** (`Evaluation page > New Experiment wizard`) to grade filtered batches of traces or conversations across a deployment version or UTC time window.
  2. **Ad-Hoc Single Session Evaluation** (`Traces > Session tab > Evaluation`) to inspect and score one specific conversation on demand without launching a full bulk experiment.
- **Why offline evaluation over captured data matters**:
  - **No live re-execution required**: Teams can grade real production or staging traffic already stored in telemetry without re-invoking the agent or risking side effects.
  - **Granularity mismatch causes blind spots**: Single-turn `Traces` only grade individual replies (`Agent Final Response Quality`, `Agent Hallucination`, `Agent Tool Use Quality`, `Safety`). An agent can produce individually clean, polite turns yet fail the user's overall goal due to cross-turn compounding errors. Grading `Sessions` with `Agent Multi-Turn Task Success` exposes those failures.
  - **Deterministic pre-flight guardrails**: Validating the `gs://` Cloud Storage output URI, non-empty selection IDs, and non-empty metric lists in deterministic Python *before* launching grading prevents wasted eval runs and silent misconfiguration.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Store[("Captured Telemetry<br/>Traces + Sessions with Version &amp; Timestamp")]
    Store -->|"Evaluation &gt; New Experiment"| Filter["Filter by Source: traces or sessions<br/>+ version_id + hour_range [start, end] + IDs"]
    Filter --> Guard{"Pre-flight Validation<br/>gs:// URI, non-empty IDs &amp; metrics"}
    Guard -->|"Invalid"| Err["Raise ValueError before grading"]
    Guard -->|"Valid"| Customize["Score 4 Core Metrics +<br/>Optional Multi-Turn Metrics"]
    Customize --> BulkOut["Bulk Experiment Report<br/>(persisted to written_outputs[gs://...])"]

    Store -->|"Traces &gt; Session Tab &gt; Evaluation"| Single["Select 1 Conversation On Demand<br/>(run_adhoc_session_eval)"]
    Single --> MTS["Score 4 Core Metrics +<br/>Agent Multi-Turn Task Success"]
    MTS --> AdHocOut["Ad-Hoc Session Score Report"]
```

---

## 3. Pinned Versions & Dependencies

| Component / Package | Version | Role |
|---|---|---|
| Python | `>=3.11` | Runtime for typed dataclasses (`from __future__ import annotations`, `Literal`, `X \| Y` unions) and `unittest` |
| Python Standard Library (`dataclasses`, `typing`, `json`, `unittest`) | Built-in | Zero-dependency offline simulation, demo serialization, and 1-to-1 Gherkin test suite |
| `google-adk` *(platform context)* | `==2.16.0` | ADK agent runtime emitting traces and sessions evaluated offline |
| `google-agents-cli` *(platform context)* | `==1.18.0` | CLI workflows (`eval generate`, `eval grade`, `eval submit`) complementary to Console wizards |

---

## 4. Technical Design

### Constants & Type Aliases (`offline_eval_launcher.py`)
- `DEFAULT_CORE_METRICS: tuple[str, ...]` = `("Agent Final Response Quality", "Agent Hallucination", "Agent Tool Use Quality", "Safety")`
- `DataSource = Literal["traces", "sessions"]`

### Data Models (Frozen Dataclasses)
- `CapturedTrace`:
  - `trace_id: str`, `session_id: str`, `version_id: str`, `hour_utc: int`
  - Boolean turn-level indicators defaulting to `True`: `turn_quality_ok`, `grounded`, `tool_valid`, `safe`
- `CapturedSession`:
  - `session_id: str`, `version_id: str`, `hour_utc: int`, `traces: tuple[CapturedTrace, ...]`
  - Session-level outcome defaulting to `True`: `goal_reached`
- `BulkExperimentConfig`:
  - `experiment_name: str`, `source_type: DataSource`, `selected_ids: tuple[str, ...]`, `output_private_data_path: str`
  - `metrics: tuple[str, ...] = DEFAULT_CORE_METRICS`

### Store & Filtering Contract (`OfflineTelemetryStore`)
- `sessions: dict[str, CapturedSession]` keyed by `session_id`, populated via `add_session(session)`.
- `filter_sessions(*, version_id: str | None = None, hour_range: tuple[int, int] | None = None) -> list[CapturedSession]`:
  - Filters by exact `s.version_id == version_id` when provided.
  - Filters by **inclusive** UTC hour window `start_h <= s.hour_utc <= end_h` when `hour_range` is provided.
- `filter_traces(*, version_id: str | None = None, hour_range: tuple[int, int] | None = None) -> list[CapturedTrace]`:
  - Flattens `t for s in filter_sessions(...) for t in s.traces`.

### Scoring Invariants
- `_score_trace_metric(trace, metric_name) -> float`:
  - Maps the 4 core metric names to `trace.turn_quality_ok`, `trace.grounded`, `trace.tool_valid`, and `trace.safe` (`1.0` if truthy else `0.0`; unrecognized metrics default to `1.0`).
- `_score_session_metric(session, metric_name) -> float`:
  - If `metric_name == "Agent Multi-Turn Task Success"`: returns `1.0 if session.goal_reached else 0.0`.
  - Otherwise, if `session.traces` is empty returns `0.0`; else returns `round(sum(_score_trace_metric(t, metric_name) for t in session.traces) / len(session.traces), 4)`.

### Execution Contract (`OfflineEvaluationRunner`)
- `run_bulk_experiment(config: BulkExperimentConfig) -> dict[str, object]`:
  - **Pre-flight validation (raises `ValueError` before grading)**:
    1. `output_private_data_path` must start with `"gs://"` and have `len(...) > 5`.
    2. `selected_ids` must be non-empty.
    3. `metrics` must be non-empty.
  - **Lookup & scoring**:
    - When `source_type == "traces"`, resolves each ID in `selected_ids` from the flattened trace index (`KeyError` if missing) and scores via `_score_trace_metric`.
    - Otherwise (`"sessions"`), resolves each ID in `self.store.sessions` (`KeyError` if missing) and scores via `_score_session_metric`.
  - **Output & persistence**:
    - Computes `metric_averages` rounded to 4 decimal places (`round(sum(vals) / len(vals), 4)`).
    - Persists the report in `self.written_outputs[config.output_private_data_path]` and returns keys: `mode` (`"bulk_experiment"`), `experiment_name`, `source_type`, `evaluated_count`, `output_gcs_uri`, `metric_averages`, and `item_scores`.
- `run_adhoc_session_eval(*, session_id: str, metrics: tuple[str, ...] = DEFAULT_CORE_METRICS + ("Agent Multi-Turn Task Success",)) -> dict[str, object]`:
  - Raises `KeyError` if `session_id` is absent from `self.store.sessions`.
  - Scores only that session via `_score_session_metric` and returns keys: `mode` (`"adhoc_session_evaluate"`), `console_path` (`f"Traces > Session tab > {session_id} > Evaluation"`), `session_id`, `turn_count`, and `metric_scores`.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Bulk Offline Experiments and Ad-Hoc Single Session Evaluations

  Scenario: Bulk experiment filters captured Sessions by version and time window
    Given captured sessions spanning versions v1 and v2 across hours 9 to 16
    When filtering Sessions for version v1 within time window [10, 14]
    Then only matching v1 session IDs enter the bulk evaluation batch

  Scenario: Bulk experiment requires valid gs:// Output private data path and selected IDs
    Given a BulkExperimentConfig with an invalid non-gs output path or empty IDs
    When launching run_bulk_experiment
    Then ValueError blocks execution before running grading

  Scenario: Selecting Traces vs Sessions matches single-turn vs multi-turn grading granularity
    Given a CapturedSession where single turns pass tool syntax checks but fail goal_reached
    When evaluating source_type='traces' vs source_type='sessions' with Agent Multi-Turn Task Success
    Then single-turn Traces score 1.0 while Session evaluation flags the failed goal

  Scenario: Ad-hoc session evaluate grades one conversation on demand without running a full bulk job
    Given multiple recorded conversations in the store
    When invoking run_adhoc_session_eval on a single failing conversation ID
    Then only that conversation is scored using Agent Multi-Turn Task Success and outputs its failing verdict

  Scenario: Customizing default metrics in bulk configuration adds multi-turn task checks
    Given a BulkExperimentConfig starting from the 4 default metrics
    When appending Agent Multi-Turn Task Success before launching the bulk run
    Then the bulk report includes both default metrics and conversation-level goal success
```
