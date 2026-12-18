# Spec: Agent Evaluation Core Concepts & Quality Flywheel

## 1. Background ("Why")

Traditional LLM evaluation treats a model as a stateless function (`one prompt -> one answer`) and grades only the final response text. That approach breaks down for tool-using, multi-turn agents: an agent can produce a polite, fluent final reply (for example, telling a user *"Your ticket is escalated with high priority"*) while silently calling the wrong tool (`close_ticket` instead of `escalate_ticket`), passing invalid parameters (`region="wrong-region"`), or drifting away from the user's goal mid-conversation.

To make evaluation trustworthy from **day zero** (starting with zero eval cases, test data, or production traces on a Google Cloud Support triage agent):
- **Immutable behavior capture (`Trace` & `Session`):** Each agent invocation must emit an immutable `Trace` (user input, ordered `ToolCall` records, model response, goal alignment), grouped inside a multi-turn `Session` so evaluators grade what the agent actually did rather than only what it said last.
- **Prerequisite `Metric` enforcement:** Deterministic gating in `EvaluationSuite._require_metrics` rejects any `Experiment` or `OnlineMonitor` run with `RuntimeError` when zero `Metric` objects are registered—ensuring teams define explicit scoring criteria before running evaluations or monitoring live traffic.
- **Root-cause clustering & Quality Flywheel:** Grouping failures into `IssueCluster` records by recurring `root_cause` enables batch fixes to ADK instructions and tool policies across *Evaluate -> Analyze -> Optimize -> Re-evaluate* laps, raising quality measurably while catching production drift early.

---

## 2. Visual Architecture

```mermaid
flowchart LR
    Agent["Deployed ADK Agent\n(Cloud Support Triage)"] --> Session["Session\n(Multi-turn Conversation)"]
    Session --> Trace["Trace 1..N\n(Immutable Inputs, Tool Calls, Output)"]
    Cases["EvalCase Set\n(Prompts + Expected Tools + Ref Answer)"] --> Suite["EvaluationSuite"]
    Metrics["Metrics\n(Prerequisite Defined First)"] --> Suite
    Trace --> Suite
    Suite --> Exp["Experiment\n(Offline Tab Report)"]
    Suite --> Mon["OnlineMonitor\n(Scheduled Traffic Sample)"]
    Exp --> Clusters["IssueCluster Analyzer\n(Group Recurring Root Causes)"]
    Mon --> Clusters
    Clusters --> Opt["Optimize ADK Instructions & Tools"]
    Opt -->|Next Quality Flywheel Lap| Agent
```

---

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>= 3.11` (verified locally on `Python 3.15.3`).
- **Offline Module Dependencies:** Python standard library only (`dataclasses`, `typing`, `json`, `unittest`) — zero external packages, network calls, or live API keys required.
- **Live Platform Alignment (Conceptual Reference):** Aligned with `google-agents-cli` (`1.18.0` eval loop: `agents-cli eval run`, `agents-cli eval analyze`, `agents-cli eval optimize`) and Gemini platform ADK agent evaluation primitives.

---

## 4. Technical Design

All offline models live in [`agent_eval_foundation.py`](../agent_eval_foundation.py) and are exercised end-to-end by [`cloud_support_flywheel_demo.py`](../cloud_support_flywheel_demo.py).

### Core Data Contracts & Invariants

- **`ToolCall`** (`@dataclass(frozen=True)`):
  - Fields: `name: str`, `params: tuple[tuple[str, str], ...] = ()`.
  - `ToolCall.from_dict(name, params=None)` normalizes dictionary parameters into a sorted tuple of `(key, value)` pairs for deterministic equality checks.
- **`Trace`** (`@dataclass(frozen=True)`):
  - Fields: `turn_index: int`, `user_input: str`, `tool_calls: tuple[ToolCall, ...]`, `model_response: str`, `goal_aligned: bool = True`.
  - Frozen dataclass guarantees recorded turn inputs, tool calls, and responses cannot be mutated after capture.
- **`Session`**:
  - Stores private `_traces: list[Trace]` keyed by `session_id: str`.
  - `add_trace(...) -> Trace` assigns 1-based `turn_index = len(self._traces) + 1`.
  - `traces` property returns an immutable `tuple[Trace, ...]` snapshot in invocation order.
- **`DeployedAgent`**:
  - Fields: `agent_id: str`, `instruction: str`, `tool_policies: dict[str, dict[str, str]]`.
  - `invoke(session, user_input) -> Trace` simulates Cloud Support routing:
    - Outage keywords (`"outage"`, `"p1"`, `"down"`): calls `escalate_ticket` (using `tool_policies.get("escalate_ticket", {"priority": "high"})`) only when `"strict_escalation"` is in `instruction`; otherwise calls `close_ticket(priority="low")` while still returning the same polite escalation message.
    - Quota keywords (`"quota"`, `"limit"`): calls `lookup_quota(region="us-central1")` only when `"check_quota_first"` is in `instruction`; otherwise calls `lookup_quota(region="wrong-region")`.
    - Fallback queries: calls `search_kb(topic="general")`.
- **`EvalCase`** (`@dataclass(frozen=True)`):
  - Fields: `case_id: str`, `prompts: tuple[str, ...]`, `reference_answer: str`, `expected_tools: tuple[ToolCall, ...]`.
- **`MetricVerdict`** & **`Metric`** (`@dataclass(frozen=True)`):
  - `Metric` carries `name: str`, `scope: Literal["single_turn", "multi_turn"]`, and `evaluator(case, session) -> MetricVerdict`.
  - Built-in metric factories:
    - `traditional_final_text_metric()`: `scope="single_turn"`, checks case-insensitive substring presence of `case.reference_answer` in the last `Trace.model_response`; fails with `root_cause="final_text_mismatch"`.
    - `tool_selection_and_params_metric()`: `scope="multi_turn"`, flattens `tool_calls` across all `session.traces` and compares to `case.expected_tools`; fails with `root_cause=f"wrong_tool:{actual_names}!=expected:{expected_names}"` when tool names differ, or `root_cause="bad_parameter"` when tool names match but parameters differ.
    - `conversation_flow_metric()`: `scope="multi_turn"`, checks `goal_aligned` on every trace in `session.traces`; fails with `root_cause="goal_drift"` if any turn drifted.

### Suite, Clustering, and Flywheel Contracts

- **`EvaluationSuite`**:
  - `_require_metrics(action)` raises `RuntimeError` whenever `self._metrics` is empty.
  - `run_experiment(*, experiment_id, cases, agent) -> ExperimentReport`: enforces `_require_metrics("Experiment")`, executes every `EvalCase` in its own `Session`, grades all registered `Metric`s, computes `pass_rate = round(passed_cases / total, 4)` (or `0.0` if empty), and groups failures into sorted `IssueCluster` tuples by `root_cause`.
  - `run_online_monitor(*, monitor_id, live_samples, min_pass_rate=0.85) -> OnlineMonitorReport`: enforces `_require_metrics("OnlineMonitor")`, scores pre-captured `(EvalCase, Session)` samples, and sets `drift_detected = pass_rate < min_pass_rate`.
- **`QualityFlywheel`**:
  - `run_lap(*, agent, cases, optimizer) -> FlywheelLapResult`: executes `lap_<n>_baseline`, invokes `optimizer(agent, baseline)`, executes `lap_<n>_post`, and records `quality_delta = round(post.pass_rate - baseline.pass_rate, 4)` alongside `baseline_clusters` and `remaining_clusters`.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Core Gemini Agent Evaluation Concepts and Quality Flywheel Loop

  Scenario: Trajectory and tool-call grading catches flaws masked by fluent final text
    Given two multi-turn Cloud Support triage sessions that produce the same polite final reply
    When Session A calls "escalate_ticket(priority='high')" and Session B calls "close_ticket(priority='low')"
    Then traditional final-text evaluation scores both sessions as passing
    But agent evaluation fails Session B for wrong tool selection and mismatched parameters

  Scenario: Metrics must be defined before running any Experiment or OnlineMonitor
    Given an EvaluationSuite configured with zero registered Metrics
    When invoking run_experiment or run_online_monitor
    Then RuntimeError rejects the run because Metrics are required prerequisites

  Scenario: Sessions preserve ordered immutable Trace invocations across turns
    Given a DeployedAgent executing two sequential turns inside a single Session
    When inspecting the Session after completion
    Then it contains 2 ordered Trace objects whose recorded tool calls and inputs are immutable

  Scenario: Failures across traces are grouped into IssueClusters by recurring root cause
    Given an Experiment report containing multiple failed traces across sessions
    When IssueCluster analysis inspects wrong_tool and bad_parameter errors
    Then failures sharing the same root cause group into unified clusters with affected case IDs

  Scenario: Completing a Quality Flywheel lap measurably raises day-zero agent quality
    Given a day-zero Cloud Support triage agent with misconfigured tool instructions scoring below 1.0
    When running Evaluate -> Analyze IssueClusters -> Optimize ADK tool instructions -> Re-evaluate
    Then pass_rate improves across Quality Flywheel laps with net positive hill-climbing delta
```
