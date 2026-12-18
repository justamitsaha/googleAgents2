# Tour the Console: Where Everything Lives

## Purpose of This Document

When you move from understanding evaluation terminology to operating an agent in **Google Cloud console > Agents**, the first friction point is knowing **where each task and piece of data lives**. In particular, seeing the word *"Evaluation"* in two different places in the console—inside a specific deployment and on a separate top-level page—often misleads teams into looking for offline run controls on a read-only trend chart, or trying to evaluate an agent before any session data exists.

**The purpose of this document** is to give you a clear mental map of the Gemini agent console layout, explain *why* evaluation controls are separated from per-deployment observability, show how `Dashboard` counts and `Traces` work together as data prerequisites, and walk through an offline Python model that encodes these navigation and readiness rules deterministically.

## What This Document Covers

- **The Split Between Per-Deployment Observability and the Evaluation Control Center:** Why `Deployments > gcp_support_agent` and the separate `Evaluation` Page serve distinct roles—and which tabs live under each.
- **Where Agent Data Lives (`Dashboard` vs. `Traces`):** How high-level session/invocation counts act as your first readiness gate, while `Traces` stores the actual single-turn invocations and multi-turn conversations evaluators grade.
- **Task-to-Surface Routing:** An unambiguous lookup table mapping common operator tasks (defining metrics, launching offline experiments, scheduling online monitors, inspecting turns, reading trends) to their owning page and tab.
- **Architecture & End-to-End Walkthrough:** A Mermaid architecture map and file-by-file walkthrough linking [`specs/console_navigation_map.md`](specs/console_navigation_map.md), [`console_workspace_model.py`](console_workspace_model.py), [`console_tour_demo.py`](console_tour_demo.py), and [`tests/test_console_workspace_model.py`](tests/test_console_workspace_model.py).
- **Local Verification & From-Scratch Adoption:** Exact commands to run the offline `unittest` suite and demo, plus a reusable checklist for structuring observability and evaluation workflows in any new project.

---

## 1. Console Layout: Why Evaluation Surfaces Are Split

Everything in this workflow lives under **Google Cloud console > Agents**. Rather than putting every button on one screen, the console separates **what belongs to a single deployed runtime** from **cross-cutting evaluation tooling**:

### 1. Per-Deployment Home Base (`Deployments > gcp_support_agent`)
Each deployed agent has its own workspace focused on runtime health, configuration, and recorded traffic across five tabs:

| Tab | Role | Key Detail |
|---|---|---|
| `Dashboard` | High-level activity summary | Displays **session** and **agent invocation** counts (plus quality trend charts once monitors run). |
| `Revisions` | Deployment version history | Tracks deployed versions of the agent. |
| `Traces` | Raw conversation store | Holds individual **traces** (single invocations) and **sessions** (multi-turn conversations) for turn-by-turn inspection. |
| `Identity` | Agent identity configuration | Manages service/runtime identity for the deployment. |
| `Evaluation` | Per-deployment quality trends | Charts quality trends **after** online monitors start running. Used to **read trends**, not to author metrics or trigger evaluation runs. |

> **Why keep the deployment `Evaluation` tab read-only?** When operating a live agent (`gcp_support_agent`), you want quick visibility into how production quality is trending alongside `Dashboard` and `Traces`. Keeping authoring (`Metrics`), offline batch runs (`Experiments`), and monitor scheduling (`Online monitors`) in a dedicated control center prevents every deployment view from becoming cluttered with reusable definitions and job controls.

### 2. Separate `Evaluation` Page (Control Center)
When you want to **create, manage, or launch** evaluations, navigate to the separate **`Evaluation`** page, which organizes the workflow into three specialized tabs:

| Tab | Purpose | Relationship to Other Tabs |
|---|---|---|
| `Metrics` | Define and reuse grading rules | Metrics authored here are referenced by both offline `Experiments` and live `Online monitors`. |
| `Experiments` | Launch offline evaluation runs and review run reports | Reads recorded conversations (`Traces`) and scores them using registered `Metrics`. |
| `Online monitors` | Configure scheduled jobs scoring samples of live production traffic | Samples live `Traces`, applies registered `Metrics`, and feeds trend data back to the deployment's `Evaluation` tab. |

### Quick Action-to-Surface Reference

| Operator Action | Owning Surface | Owning Tab |
|---|---|---|
| Define or reuse a grading metric | `Evaluation Page` | `Metrics` |
| Start an offline experiment or read its report | `Evaluation Page` | `Experiments` |
| Schedule a live-traffic monitor | `Evaluation Page` | `Online monitors` |
| Check session and invocation counts | `Deployment: gcp_support_agent` | `Dashboard` |
| Inspect turn-by-turn prompts, tools, and replies | `Deployment: gcp_support_agent` | `Traces` |
| Read quality trend charts over time | `Deployment: gcp_support_agent` | `Evaluation` |

---

## 2. Where Agent Data Lives: `Dashboard` vs. `Traces`

Evaluators do not grade abstract agent code—they grade **recorded conversations and invocations**. Before launching an evaluation or debugging a failure, check two tabs under your deployment:

### `Dashboard` Tab: Your First Readiness Signal
- **What it shows:** High-level **session** counts (multi-turn conversations) and **agent invocation** counts (individual turns), along with quality trend charts on the `Evaluation` view once monitors run.
- **Why check it first:** **Zero counts mean nothing exists to evaluate yet.** On a freshly deployed `gcp_support_agent` with `0` sessions and `0` invocations, starting an offline experiment has no recorded traffic to score.

### `Traces` Tab: Raw Data for Evaluators and Debugging
- **What it shows:** The actual **traces** (single invocations) and **sessions** (multi-turn conversations) recorded by the runtime.
- **Why it matters for both grading and debugging:**
  - Evaluators (`Experiments` and `Online monitors`) read directly from this recorded session/trace data.
  - Operators can open any individual session ID on `Traces` to inspect turn-by-turn user inputs, tool calls, and agent responses—verifying that the raw turns match the summary counts on `Dashboard`.

---

## Architecture & End-to-End Walkthrough

The lesson implements the console layout, readiness gate, and data flow as an offline Python workspace model driven by [`specs/console_navigation_map.md`](specs/console_navigation_map.md).

```mermaid
flowchart TB
    Root["Google Cloud Console > Agents"] --> Dep["Deployments > gcp_support_agent"]
    Root --> EvalPage["Separate Evaluation Page\n(Control Center)"]

    subgraph DepTabs["Deployment Tabs"]
        Dash["Dashboard Tab\nSession & Invocation Counts"]
        Traces["Traces Tab\nRaw Sessions & Turn-by-Turn Traces"]
        Rev["Revisions & Identity Tabs"]
        EvalTab["Deployment Evaluation Tab\nTrend Charts After Monitors Run"]
    end
    Dep --> DepTabs

    subgraph EvalTabs["Evaluation Page Tabs"]
        Metrics["Metrics Tab\nDefine & Reuse Grading Rules"]
        Exp["Experiments Tab\nStart Offline Runs & Reports"]
        Mon["Online Monitors Tab\nScheduled Live Traffic Scoring"]
    end
    EvalPage --> EvalTabs

    Traces -.->|"Supplies Recorded Data"| Exp
    Traces -.->|"Supplies Live Samples"| Mon
    Mon -->|"Populates Trend Charts"| EvalTab
```

### How the Lesson Files Connect

| File | Role |
|---|---|
| [`specs/console_navigation_map.md`](specs/console_navigation_map.md) | SDD specification: architectural rationale, Mermaid topology, pinned versions, component contracts, and 5 Gherkin scenarios. |
| [`console_workspace_model.py`](console_workspace_model.py) | Deterministic Python model of operator routing, per-deployment observability (`AgentDeploymentHub`), and the evaluation control center (`EvaluationControlCenter`). |
| [`console_tour_demo.py`](console_tour_demo.py) | End-to-end offline walkthrough script (`run_demo()`) printing JSON output across routing, zero-data readiness, traces, experiments, and monitor trends. |
| [`tests/test_console_workspace_model.py`](tests/test_console_workspace_model.py) | `unittest` suite mapping 1-to-1 to the 5 Gherkin scenarios plus a demo check. |

### Walkthrough of [`console_workspace_model.py`](console_workspace_model.py)

1. **Unambiguous Action Routing (`ACTION_ROUTE_MAP` and `resolve_console_location`):**
   - Maps all 8 operator actions (such as `"define_metric"`, `"start_experiment"`, `"schedule_online_monitor"`, `"view_session_counts"`, `"inspect_conversation_turns"`, and `"read_quality_trends"`) to `(surface, tab)`.
   - Substitutes custom deployment names into `"Deployment: <deployment_name>"` and raises `ValueError` for unknown actions.
2. **Per-Deployment Hub (`AgentDeploymentHub`):**
   - Exposes `tabs = ("Dashboard", "Revisions", "Traces", "Identity", "Evaluation")` with default `name = "gcp_support_agent"`.
   - `record_session()` stores `RecordedSession` objects (each holding ordered `TraceTurn` records with `turn_number`, `user_prompt`, `tool_called`, and `response_text`).
   - `dashboard_summary()` aggregates `session_count`, `invocation_count`, and the readiness flag `has_eval_data` (`session_count > 0 and invocation_count > 0`).
   - `inspect_trace_session()` retrieves a specific `RecordedSession` from `Traces` by `session_id` (or raises `KeyError`), while `evaluation_tab_trends()` returns `MonitorTrendPoint` records—staying empty `()` until an online monitor runs.
3. **Evaluation Control Center (`EvaluationControlCenter`):**
   - Exposes `tabs = ("Experiments", "Metrics", "Online monitors")`.
   - `create_metric()` registers a `MetricRule` on `metrics_tab`.
   - `start_experiment()` enforces two prerequisites before scoring sessions into an `ExperimentRun`: `dashboard_summary()["has_eval_data"]` must be `True` (else `RuntimeError`), and all requested `metric_names` must exist on `metrics_tab` (else `KeyError`).
   - `schedule_online_monitor()` validates registered metrics and stores the monitor configuration on `online_monitors_tab`.
   - `execute_online_monitor()` scores recorded sessions from `Traces` and pushes a `MonitorTrendPoint` to `deployment.append_monitor_trend(point)`, populating `Deployment > Evaluation`.

### Walkthrough of [`tests/test_console_workspace_model.py`](tests/test_console_workspace_model.py)

Each test verifies one Gherkin scenario in [`specs/console_navigation_map.md`](specs/console_navigation_map.md) plus the demo runner:
- `test_scenario_1_route_operator_tasks_to_exact_surfaces`: Confirms `resolve_console_location` maps metric, experiment, monitor, dashboard, trace, and trend actions to exact `(surface, tab)` pairs.
- `test_scenario_2_zero_dashboard_counts_block_evaluation`: Confirms a fresh `AgentDeploymentHub` reports `0` sessions, `0` invocations, `has_eval_data == False`, and raises `RuntimeError` if `start_experiment` is called.
- `test_scenario_3_deployment_evaluation_tab_requires_online_monitor`: Confirms `evaluation_tab_trends()` starts empty `()` and populates only after `schedule_online_monitor` and `execute_online_monitor` run.
- `test_scenario_4_evaluation_page_tabs_operate_cleanly`: Confirms `EvaluationControlCenter` exposes `("Experiments", "Metrics", "Online monitors")`, creates metrics, and records an `ExperimentRun` (`pass_rate == 0.5` when 1 of 2 sessions calls `"wrong_tool"`).
- `test_scenario_5_traces_tab_exposes_turn_by_turn_inspection`: Confirms `inspect_trace_session` exposes ordered turns (`[1, 2]`, `["tool_a", "tool_b"]`) consistent with `Dashboard` counts (`session_count == 1`, `invocation_count == 2`).
- `test_demo_runs_cleanly`: Executes `run_demo()` from [`console_tour_demo.py`](console_tour_demo.py) and asserts key output fields.

---

## Local Verification

Run all verification commands from inside this lesson directory (`7_Evaluate Agents with Gemini/2_Tour the console - Where everything lives`):

```bash
# 1. Run all 6 offline unit tests mapped to the Gherkin scenarios
python -m unittest discover -s tests -v

# 2. Run the interactive console walkthrough demo (outputs JSON)
python console_tour_demo.py
```

When the demo runs, it walks through the exact sequence operators follow in the console: confirming `initial_has_eval_data` is `false` and `initial_trends_count` is `0`, recording 2 sessions (`3` total turns) so `populated_dashboard` reflects `has_eval_data: true`, inspecting `sess_101` turn-by-turn, creating the `tool_correctness` metric, running offline experiment `exp_day_1`, and executing online monitor `hourly_prod_check` to populate `deployment_trends_after_monitor`.

---

## Applying These Principles From Scratch in Any New Project

Whenever you set up or document an agent evaluation workflow in a brand-new project (on Google Cloud or any observability/evaluation stack), apply these practices from day one:

1. **Separate Deployment Observability From Evaluation Control:** Keep per-deployment runtime views (`Dashboard`, `Traces`, read-only trend charts) distinct from authoring and batch-run controls (`Metrics`, `Experiments`, `Online monitors`) in both your runbooks and internal tooling.
2. **Gate Evaluation Runs on Activity Readiness:** Before triggering an offline evaluation suite or debugging an empty report, verify summary counts (`session_count > 0` and `invocation_count > 0`) so teams immediately spot missing telemetry rather than misreading empty results as agent bugs.
3. **Require Metric Definitions Before Execution:** Enforce in config and scripts that every experiment or monitor references an explicitly registered metric—never ad-hoc, unversioned grading criteria.
4. **Always Pair Summary Counts With Turn-Level Traces:** Use summary dashboards to detect volume or trend shifts, and immediately drop into raw multi-turn traces (`Traces`) to inspect exact prompts, tool calls, and replies before changing prompts or tools.
5. **Model Console & Operational Contracts Offline First:** Capture navigation, readiness checks, and state transitions in an SDD spec (`specs/<topic>.md`) with 1-to-1 offline `unittest` coverage so team conventions are testable without cloud credentials.
