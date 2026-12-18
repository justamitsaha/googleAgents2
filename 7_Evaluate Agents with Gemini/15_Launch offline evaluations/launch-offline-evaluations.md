# Launch Offline Evaluations: Bulk Experiments & Ad-Hoc Session Checks

## Purpose of This Document

When debugging or auditing an AI agent, you do not always want to re-run live prompts against an LLM—especially when investigating historical production incidents, comparing two deployed agent versions, or verifying whether a multi-turn conversation actually solved a user's goal. **Offline evaluation** solves this by grading **captured telemetry you already have** (`Traces` and `Sessions`).

**The purpose of this document** is to explain *why* offline evaluation uses two complementary workflows—**Bulk Experiments** and **Ad-Hoc Single Session Evaluations**—*how* single-turn `Traces` differ from multi-turn `Sessions` when choosing metrics, and *how* the reference Python implementation in this folder enforces pre-flight guardrails and scoring contracts offline.

### What This Document Covers
1. **Why Offline Evaluation Over Captured Data Matters**: Grading historical telemetry without re-invoking live agents.
2. **Traces vs. Sessions & Metric Granularity**: Why single-turn metrics miss compounding cross-turn failures unless paired with `Agent Multi-Turn Task Success`.
3. **Workflow 1 — Bulk Evaluation (`Evaluation page > New Experiment wizard`)**: Filtering by source, version, and time window, validating `gs://` output paths, and customizing metrics.
4. **Workflow 2 — Ad-Hoc Single Session Evaluation (`Traces > Session tab`)**: Inspecting and grading one conversation on demand.
5. **Architecture & End-to-End Walkthrough**: Connecting the concepts to [`specs/offline_eval_launcher.md`](specs/offline_eval_launcher.md), [`offline_eval_launcher.py`](offline_eval_launcher.py), [`offline_eval_demo.py`](offline_eval_demo.py), and [`tests/test_offline_eval_launcher.py`](tests/test_offline_eval_launcher.py).
6. **Local Verification**: Running the offline test suite and demo script.
7. **Applying These Principles From Scratch in Any New Project**: A practical checklist for adopting bulk and ad-hoc offline evaluations in any new agent project.

---

## 1. Why Offline Evaluation Over Captured Data Matters

Live evaluation runs your agent against a synthetic dataset right now. **Offline evaluation** works in reverse: your deployed or local agent has already emitted telemetry (`Traces` and `Sessions`) during earlier runs, and you grade that captured record after the fact.

This pattern solves three recurring engineering problems:
- **Zero live-execution risk or latency**: You can audit real user conversations or staging traffic without re-triggering external tools, databases, or APIs.
- **Scoped regression hunting**: By tagging captured telemetry with a deployment `version_id` and timestamp (`hour_utc`), you can slice a specific release (e.g., `v1`) inside a specific incident window (e.g., UTC hours `[10, 14]`) rather than scoring every record in storage.
- **Two speeds of investigation**: Teams need both **wide statistical sweeps** across dozens or thousands of runs (*Bulk Experiments*) and **surgical single-conversation inspection** when triaging a specific bug report (*Ad-Hoc Single Session Evaluation*).

---

## 2. Traces vs. Sessions & Choosing the Right Metrics

Choosing the right data source (`Traces` vs. `Sessions`) determines what kinds of failures your evaluation can actually see:

| Data Source | Granularity | Default Core Metrics | Blind Spot If Used Alone |
|---|---|---|---|
| **`Traces`** | Individual single turns | 1. `Agent Final Response Quality`<br/>2. `Agent Hallucination`<br/>3. `Agent Tool Use Quality`<br/>4. `Safety` | Each reply may be polite, grounded, and syntactically valid (`1.0`), yet the conversation as a whole loops or abandons the user's goal. |
| **`Sessions`** | Complete multi-turn conversations | All 4 core metrics (averaged across turns) **plus** multi-turn metrics such as `Agent Multi-Turn Task Success` | Without appending `Agent Multi-Turn Task Success`, a `Sessions` run still only averages single-turn scores and hides failed goals. |

> **Key takeaway:** Whenever a conversation spans multiple turns, evaluate **`Sessions`** and add **`Agent Multi-Turn Task Success`** so compounding cross-turn errors cannot hide behind clean individual turns.

---

## 3. Workflow 1: Bulk Evaluation (`Evaluation page > New Experiment wizard`)

Use the **Bulk Evaluation** workflow when you want to score multiple captured items together to measure quality across a release version or time window:

1. **Choose the data source**: Select **`Traces`** (single turns) or **`Sessions`** (whole multi-turn conversations).
2. **Filter and select target IDs**: Narrow stored telemetry by **Version** (`version_id`) and **time window** (`hour_range`), then select the matching IDs to include in the batch.
3. **Provide a Cloud Storage output URI**: Set **`Output private data path`** to a valid `gs://...` Cloud Storage URI where bulk experiment artifacts and per-item scores are persisted.
   - *Guardrail:* Deterministic validation rejects missing/non-`gs://` paths, empty ID selections, and empty metric lists *before* any grading runs.
4. **Customize the 4 default core metrics and launch**: Start from `DEFAULT_CORE_METRICS` (`Agent Final Response Quality`, `Agent Hallucination`, `Agent Tool Use Quality`, `Safety`), append multi-turn metrics such as **`Agent Multi-Turn Task Success`** when grading `Sessions`, and launch the experiment.

In CLI-driven workflows (`agents-cli eval`), the equivalent separation of capture and grading is running `agents-cli eval generate` to record traces/sessions and `agents-cli eval grade` (or `agents-cli eval submit` for managed batch runs) over those captured artifacts.

---

## 4. Workflow 2: Ad-Hoc Single Session Evaluation (`Traces > Session tab`)

Use **Ad-Hoc Single Session Evaluation** when investigating one specific conversation—for example, a user complaint or an outlier trace—without configuring or paying for a full bulk experiment:

1. Open **Traces** in the console and switch to the **Session** tab.
2. Select the target conversation, open its **Evaluation** sub-tab, and click **Evaluate**.
3. Inspect **`Agent Multi-Turn Task Success`** alongside the 4 core metrics to expose compounding cross-turn failures hidden behind individually polite, valid replies.

---

## 5. Architecture & End-to-End Walkthrough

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

This lesson models both console workflows in pure, offline Python anchored to a single SDD specification:

- **Specification ([`specs/offline_eval_launcher.md`](specs/offline_eval_launcher.md))**: Defines the background rationale, Mermaid architecture, pinned versions, technical contracts for `OfflineTelemetryStore` and `OfflineEvaluationRunner`, and 5 Gherkin acceptance scenarios.
- **Core Module ([`offline_eval_launcher.py`](offline_eval_launcher.py))**:
  - `CapturedTrace` & `CapturedSession`: Immutable dataclasses capturing turn-level flags (`turn_quality_ok`, `grounded`, `tool_valid`, `safe`) and conversation-level outcome (`goal_reached`), tagged with `version_id` and `hour_utc`.
  - `BulkExperimentConfig`: Captures `experiment_name`, `source_type` (`"traces"` or `"sessions"`), `selected_ids`, `output_private_data_path`, and `metrics` (defaulting to `DEFAULT_CORE_METRICS`).
  - `OfflineTelemetryStore`: Implements `add_session`, `filter_sessions` (exact `version_id` and inclusive `start_h <= s.hour_utc <= end_h`), and `filter_traces`.
  - `OfflineEvaluationRunner`:
    - `run_bulk_experiment(config)` enforces pre-flight `ValueError` checks (`gs://` URI with `len > 5`, non-empty `selected_ids`, non-empty `metrics`), grades either single turns or full sessions, computes 4-decimal `metric_averages`, and stores the report under `written_outputs[output_private_data_path]`.
    - `run_adhoc_session_eval(session_id=...)` grades a single conversation on demand using `DEFAULT_CORE_METRICS + ("Agent Multi-Turn Task Success",)` and returns its `console_path`, `turn_count`, and `metric_scores`.
- **Runnable Demo ([`offline_eval_demo.py`](offline_eval_demo.py))**: Populates 3 sessions across `v1` and `v2`, filters `v1` within `[10, 14]` (`sess_v1_ok` and `sess_v1_compound_bug`), runs a 5-metric bulk experiment to `gs://gcp-support-evals/bulk/v1_midday_audit.json` (`Agent Multi-Turn Task Success` averages `0.5`), and drills into `sess_v1_compound_bug` via `run_adhoc_session_eval` (showing `1.0` across all 4 single-turn metrics but `0.0` on `Agent Multi-Turn Task Success`).
- **1-to-1 Gherkin Test Suite ([`tests/test_offline_eval_launcher.py`](tests/test_offline_eval_launcher.py))**: Verifies all 5 Gherkin scenarios plus `test_demo_runs_cleanly` completely offline via `unittest`.

---

## 6. Local Verification

Run the unit tests and local demo directly inside this lesson directory (`15_Launch offline evaluations`):

- **Run all unit tests:**
  ```powershell
  python -m unittest discover -s tests -v
  ```
  *Expected result:* All 6 tests (`test_scenario_1_...` through `test_scenario_5_...` plus `test_demo_runs_cleanly`) pass.

- **Run the end-to-end offline demo:**
  ```powershell
  python offline_eval_demo.py
  ```
  *Expected output:* JSON containing `filtered_v1_ids` (`["sess_v1_ok", "sess_v1_compound_bug"]`), `bulk_metric_averages` (with `"Agent Multi-Turn Task Success": 0.5`), and `adhoc_single_session` (showing `"turn_count": 2` and `"Agent Multi-Turn Task Success": 0.0` for `sess_v1_compound_bug`).

---

## 7. Applying These Principles From Scratch in Any New Project

When adopting offline bulk and ad-hoc evaluation in any brand-new agent project:

1. **Tag every emitted trace and session with metadata at capture time**: Always record `version_id` (release/prompt revision) and timestamp (`hour_utc` or ISO timestamp) on stored telemetry so bulk experiments can isolate a single deployment window cleanly.
2. **Preserve both turn-level and session-level boundaries**: Store individual turns (`Traces`) for low-level tool/grounding debugging, and group them under conversation IDs (`Sessions`) with an explicit end-to-end outcome signal.
3. **Never rely on single-turn metrics alone for multi-turn agents**: Start with the 4 core quality checks (response quality, hallucination/grounding, tool use quality, safety), and always append a conversation-level goal metric (`Agent Multi-Turn Task Success` / `multi_turn_task_success`) whenever evaluating `Sessions`.
4. **Validate batch configs deterministically before grading**: Enforce `gs://` output paths, non-empty target IDs, and non-empty metric selections in code before dispatching any LLM-judge job.
5. **Pair bulk sweeps with ad-hoc single-session triage**: Use bulk runs (or `agents-cli eval grade` / `agents-cli eval submit`) to track version-level averages, and use single-session inspection (`Traces > Session tab > Evaluation`) whenever an average dips so you can inspect the exact failing conversation quickly.
6. **Keep a 1-to-1 offline test harness**: Mirror your filtering, guardrail, and metric-granularity rules in fast `unittest` cases so regressions fail locally in milliseconds without cloud credentials.
