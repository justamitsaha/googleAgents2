# Spec: Gemini Console Evaluation Layout & Data Map

## 1. Background ("Why")

Operators debugging or evaluating a deployed ADK agent under **Google Cloud console > Agents** interact with two distinct surfaces that share similar vocabulary (`Evaluation`, `Traces`, `Metrics`) but own completely different responsibilities:

- **Per-Deployment Home Base (`Deployments > gcp_support_agent`)**: Houses runtime observability and read-only reporting across five tabs (`Dashboard`, `Revisions`, `Traces`, `Identity`, `Evaluation`). Its `Evaluation` tab only plots quality trends **after** an Online monitor has executed—it is a consumption surface, not a control panel.
- **Separate `Evaluation` Page (Control Center)**: Houses evaluation authoring and execution across three dedicated tabs (`Experiments`, `Metrics`, `Online monitors`).

Modeling these boundaries deterministically outside an LLM prevents three recurring operational mistakes:
1. Looking for a "Run Evaluation" button on the per-deployment `Evaluation` tab when metrics, offline experiments, and monitors live on the separate `Evaluation` Page.
2. Launching offline experiments against a freshly deployed agent whose `Dashboard` shows zero sessions and zero invocations (no data exists to grade).
3. Treating top-line `Dashboard` counts as a substitute for inspecting raw turn-by-turn `Traces` (user prompt, tool call, and response per turn).

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| Python | `>=3.11` | Runtime for standard-library offline model (`dataclasses`, `json`, `unittest`) |
| `google-adk` | `==2.16.0` | Target ADK 2.0 platform runtime context (not imported by the offline model) |
| `google-agents-cli` | `==1.18.0` | Lifecycle CLI and evaluation workflow context (`agents-cli eval`) |

> **Offline execution:** [`console_workspace_model.py`](../console_workspace_model.py), [`console_tour_demo.py`](../console_tour_demo.py), and [`tests/test_console_workspace_model.py`](../tests/test_console_workspace_model.py) rely exclusively on the Python standard library and run without credentials or network access.

## 4. Technical Design

### Action Routing Contract (`ACTION_ROUTE_MAP` & `resolve_console_location`)
- `resolve_console_location(action: str, deployment_name: str = "gcp_support_agent") -> tuple[str, str]` resolves an operator action to `(surface, tab)`.
- Supported actions in `ACTION_ROUTE_MAP`:
  - `"define_metric"`, `"reuse_metric"` -> `("Evaluation Page", "Metrics")`
  - `"start_experiment"`, `"read_experiment_report"` -> `("Evaluation Page", "Experiments")`
  - `"schedule_online_monitor"` -> `("Evaluation Page", "Online monitors")`
  - `"view_session_counts"` -> `("Deployment: <deployment_name>", "Dashboard")`
  - `"inspect_conversation_turns"` -> `("Deployment: <deployment_name>", "Traces")`
  - `"read_quality_trends"` -> `("Deployment: <deployment_name>", "Evaluation")`
- Unknown actions raise `ValueError`.

### Immutable Domain Models (`@dataclass(frozen=True)`)
- `TraceTurn(turn_number: int, user_prompt: str, tool_called: str, response_text: str)`: Single invocation turn stored on `Traces`.
- `RecordedSession(session_id: str, turns: tuple[TraceTurn, ...])`: Multi-turn conversation stored on `Traces`.
- `MetricRule(name: str, criterion: str)`: Reusable grading rule authored on `Evaluation Page > Metrics`.
- `ExperimentRun(run_id: str, metric_names: tuple[str, ...], sessions_evaluated: int, pass_rate: float)`: Offline evaluation run recorded on `Evaluation Page > Experiments`.
- `MonitorTrendPoint(monitor_name: str, sample_size: int, pass_rate: float)`: Trend chart point pushed to `Deployment > Evaluation`.

### Component Contracts & Invariants
1. **`AgentDeploymentHub`** (`name: str = "gcp_support_agent"`, `tabs = ("Dashboard", "Revisions", "Traces", "Identity", "Evaluation")`):
   - `record_session(session)` stores `RecordedSession` by `session_id` in `_sessions`.
   - `dashboard_summary()` returns `{"deployment": self.name, "session_count": int, "invocation_count": int, "has_eval_data": bool}` where `invocation_count` is the sum of `len(s.turns)` across sessions and `has_eval_data` is `session_count > 0 and invocation_count > 0`.
   - `inspect_trace_session(session_id)` returns the matching `RecordedSession` or raises `KeyError`.
   - `list_trace_sessions()` returns `tuple[RecordedSession, ...]`.
   - `append_monitor_trend(point)` appends a `MonitorTrendPoint` to `_monitor_trends`.
   - `evaluation_tab_trends()` returns `tuple[MonitorTrendPoint, ...]`, remaining empty `()` until at least one Online monitor executes.
2. **`EvaluationControlCenter`** (`tabs = ("Experiments", "Metrics", "Online monitors")`):
   - `create_metric(name, criterion)` registers a `MetricRule` in `metrics_tab`.
   - `start_experiment(*, run_id, metric_names, deployment)` raises `RuntimeError` if `deployment.dashboard_summary()["has_eval_data"]` is `False`, raises `KeyError` if any metric in `metric_names` is missing from `metrics_tab`, evaluates every recorded session (passing when `all(turn.tool_called != "wrong_tool" for turn in s.turns)`), computes `pass_rate = round(passed / len(sessions), 4)`, appends an `ExperimentRun` to `experiments_tab`, and returns it.
   - `schedule_online_monitor(monitor_name, metric_names)` raises `KeyError` if any metric is missing from `metrics_tab`; otherwise stores `(metric_names)` under `online_monitors_tab[monitor_name]`.
   - `execute_online_monitor(monitor_name, deployment)` raises `KeyError` if `monitor_name` is not scheduled and `RuntimeError` if `deployment.list_trace_sessions()` is empty; otherwise computes `pass_rate = round(passed / len(sessions), 4)`, builds a `MonitorTrendPoint`, calls `deployment.append_monitor_trend(point)`, and returns `point`.

## 5. Gherkin Scenarios

```gherkin
Feature: Gemini Platform Console Navigation and Data Inspection

  Scenario: Routing operator tasks to the exact console surface without confusion
    Given an operator managing gcp_support_agent in Google Cloud Console > Agents
    When routing actions across defining metrics, launching offline runs, inspecting turn traces, reading counts, and viewing monitor trends
    Then each action resolves unambiguously to its owning page and tab

  Scenario: Dashboard zero session and invocation counts block evaluation readiness
    Given a freshly deployed gcp_support_agent with zero recorded sessions and invocations on the Dashboard tab
    When checking evaluation data readiness
    Then readiness fails reporting that zero activity counts mean no data is available to evaluate

  Scenario: Deployment Evaluation trend charts require an active Online monitor
    Given the Deployment > Evaluation tab before any Online monitor has run
    When reading quality trends before vs after creating and running an Online monitor
    Then trends remain empty prior to monitor execution and populate once monitor runs record scores

  Scenario: Evaluation Page enforces Experiments, Metrics, and Online monitors separation
    Given the separate Evaluation page control center
    When authoring a reusable Metric, launching an offline Experiment, and scheduling an Online monitor
    Then each operation executes cleanly on its dedicated tab and surfaces recorded reports

  Scenario: Traces tab exposes raw multi-turn sessions for turn-by-turn inspection
    Given recorded invocations in gcp_support_agent
    When opening a session ID on the Traces tab
    Then operators inspect ordered turn inputs, tool calls, and replies matching Dashboard counts
```
