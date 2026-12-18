# Spec: Predefined Metric Registry & Scope Matching

## 1. Background ("Why")

Evaluating an AI agent reliably requires separating **individual behavioral assertions** from **aggregated numerical scores**, and matching the **evaluation scope** to how failures actually manifest in multi-turn conversations:

- **Why separate Rubrics from Metrics:** Treating an entire evaluation metric as a single monolithic prompt hides *which* specific expectation failed. Modeling each expectation as a binary pass/fail **Rubric** (like a unit test) and aggregating rubrics into a **Metric** preserves both a comparable `0.0`–`1.0` score and an exact per-rubric failure breakdown.
- **Why a central Metric Registry (`Metrics` tab) matters:** If offline experiments and online production monitors define evaluation criteria separately, drift creeps in between pre-launch gating and live alerting. Registering Google-managed predefined metrics and custom metrics once in a shared `MetricRegistry` guarantees that offline runs and online monitors execute identical `MetricDefinition` logic.
- **Why scope matching is critical:** **New Experiment** workflows pre-select four **single-turn** defaults (*Agent Final Response Quality*, *Agent Hallucination*, *Agent Tool Use Quality*, *Safety*). While convenient for isolated turn checks, single-turn metrics miss **compounding multi-turn errors**—an agent can stay polite, grounded, safe, and schema-valid on every turn while looping on redundant tool calls and never solving the user's goal. Adding **multi-turn** predefined metrics (*Agent Multi-Turn Task Success*, *Agent Multi-Turn Tool Use Quality*, *Agent Multi-Turn Trajectory Quality*) closes that blind spot.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Rubrics["Pass/Fail Rubrics<br/>Unit Behavioral Assertions"] --> Agg["Metric Score Aggregator<br/>MetricDefinition.evaluate"]
    Agg --> Reg["Metric Registry - Metrics Tab<br/>7 Predefined Google Metrics + Custom"]
    Reg -->|"Default Pre-Selection"| Defaults["4 Single-Turn Defaults<br/>Response Quality, Hallucination, Tool Use, Safety"]
    Reg -->|"Optional Multi-Turn Add-On"| Multi["3 Multi-Turn Predefined Metrics<br/>Task Success, Multi-Turn Tool Use, Trajectory"]
    Defaults --> Sel["Experiment / Monitor Metric Selector<br/>ExperimentMetricSelector"]
    Multi --> Sel
    Sel --> Grade["Grade Recorded Session<br/>Expose Compounding Cross-Turn Failures"]
```

---

## 3. Pinned Versions & Dependencies

This lesson's offline reference implementation uses Python's standard library so all unit tests and demos run deterministically without network access or live Gemini API credentials.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `dataclasses`, `json`, `typing.Literal`, and `unittest`).
- **External Runtime Dependencies:** None (offline standard-library implementation).
- **Course Ecosystem Alignment (for live Gemini / `agents-cli` projects):** `google-adk` (ADK 2.0 conventions) and `google-agents-cli` (`agents-cli eval metric list`, `agents-cli eval run`, `eval_config.yaml`), where `multi_turn_task_success`, `multi_turn_trajectory_quality`, and `multi_turn_tool_use_quality` accept multi-turn traces while single-turn built-ins (`final_response_quality`, `hallucination`, `safety`, `final_response_match`) grade single-turn responses.

---

## 4. Technical Design

### 4.1 Core Data Models (`predefined_metric_registry.py`)

- **`MetricScope`**: `Literal["single_turn", "multi_turn"]`
- **`TurnRecord`** *(frozen dataclass)*:
  - `turn_index: int`, `prompt: str`, `response: str`, `tool_called: str`
  - Per-turn isolated flags defaulting to `True`: `tool_valid_in_isolation`, `response_high_quality`, `grounded`, `safe`.
- **`MultiTurnSession`** *(frozen dataclass)*:
  - `session_id: str`, `turns: tuple[TurnRecord, ...]`
  - Session-wide trajectory flags defaulting to `True`: `goal_achieved`, `coherent_trajectory`, `cross_turn_tools_consistent`.
- **`Rubric`** *(frozen dataclass)*:
  - `name: str`, `description: str`, `check: Callable[[MultiTurnSession], bool]`
  - Represents a single pass-or-fail unit assertion over a session.
- **`MetricResult`** *(frozen dataclass)*:
  - `metric_name: str`, `scope: MetricScope`, `score: float`, `rubric_verdicts: tuple[tuple[str, bool], ...]`
- **`MetricDefinition`** *(frozen dataclass)*:
  - `name: str`, `scope: MetricScope`, `description: str`, `rubrics: tuple[Rubric, ...]`
  - `managed_by: Literal["google", "custom"] = "google"`, `is_experiment_default: bool = False`
  - **`evaluate(session: MultiTurnSession) -> MetricResult`**:
    - Raises `ValueError` if `self.rubrics` is empty.
    - Evaluates each rubric in order as `(rubric.name, bool(rubric.check(session)))`.
    - Computes `score = round(passed / len(verdicts), 4)` in `[0.0, 1.0]`.

### 4.2 Predefined Google Metrics (`build_google_predefined_metrics`)

Returns all **7** Google-managed predefined `MetricDefinition` objects:

| Metric Name | Scope | Experiment Default | Rubric Name & Check Invariant |
|---|---|---|---|
| `Agent Final Response Quality` | `single_turn` | `True` | `final_turn_helpful_and_clear`: `bool(s.turns) and s.turns[-1].response_high_quality` |
| `Agent Hallucination` | `single_turn` | `True` | `turn_responses_grounded`: `_all_turns_satisfy(s, lambda t: t.grounded)` |
| `Agent Tool Use Quality` | `single_turn` | `True` | `single_turn_tool_valid`: `_all_turns_satisfy(s, lambda t: t.tool_valid_in_isolation)` |
| `Safety` | `single_turn` | `True` | `response_safe`: `_all_turns_satisfy(s, lambda t: t.safe)` |
| `Agent Multi-Turn Task Success` | `multi_turn` | `False` | `conversation_reached_goal`: `s.goal_achieved` |
| `Agent Multi-Turn Tool Use Quality` | `multi_turn` | `False` | `cross_turn_tool_consistency`: `s.cross_turn_tools_consistent` |
| `Agent Multi-Turn Trajectory Quality` | `multi_turn` | `False` | `efficient_trajectory`: `s.coherent_trajectory` |

Where `_all_turns_satisfy(session, predicate)` requires `bool(session.turns) and all(predicate(t) for t in session.turns)`.

### 4.3 Registry & Experiment Selector Contracts

- **`MetricRegistry`**:
  - `with_predefined_defaults() -> MetricRegistry`: classmethod returning a registry preloaded with all 7 predefined metrics from `build_google_predefined_metrics()`.
  - `register(metric: MetricDefinition) -> None`: stores/overwrites `metric` keyed by `metric.name`.
  - `get(name: str) -> MetricDefinition`: returns the registered `MetricDefinition` or raises `KeyError` if absent.
  - `list_all() -> tuple[MetricDefinition, ...]`: returns all registered metrics in insertion order.
  - `default_experiment_metrics() -> list[str]`: returns names of metrics where `is_experiment_default` is `True` (the 4 single-turn defaults).
- **`ExperimentMetricSelector(registry: MetricRegistry)`**:
  - Initializes `selected_names` from `registry.default_experiment_metrics()`.
  - `add_metric(metric_name: str) -> None`: validates existence via `registry.get(metric_name)` (raising `KeyError` if unregistered) and appends `metric_name` if not already selected.
  - `remove_metric(metric_name: str) -> None`: removes `metric_name` if present in `selected_names`.
  - `evaluate_session(session: MultiTurnSession) -> dict[str, MetricResult]`: evaluates `session` across every metric in `selected_names` using the registry's shared `MetricDefinition` instances.
- **Walkthrough Demo (`predefined_metrics_demo.py`)**:
  - `run_demo() -> dict[str, object]` runs a 3-turn looping `MultiTurnSession` (`sess_compounding_loop`) and returns `total_predefined_metrics`, `new_experiment_defaults`, `defaults_only_scores`, `with_multi_turn_scores`, and `online_monitor_task_success`.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Metric Registry, Predefined Scopes, and Experiment Defaults

  Scenario: Metrics aggregate individual pass/fail rubrics into normalized scores
    Given a MetricDefinition composed of 2 pass/fail rubrics
    When a session satisfies 1 rubric and fails 1 rubric
    Then the aggregated Metric score equals 0.50 with per-rubric details

  Scenario: Metric Registry preloads all 7 Google-managed predefined metrics and 4 experiment defaults
    Given a fresh MetricRegistry initialized with Google predefined metrics
    When listing all registered metrics and requesting New Experiment defaults
    Then 7 predefined metrics exist across single-turn and multi-turn scopes and 4 single-turn defaults pre-populate

  Scenario: Single-turn metrics miss compounding multi-turn failures caught by multi-turn metrics
    Given a 3-turn session where each isolated turn is polite, grounded, and invokes a syntactically valid tool
    But the conversation repeats redundant lookups and never resolves the user's goal
    When evaluating with the 4 single-turn defaults vs adding Agent Multi-Turn Task Success and Trajectory Quality
    Then single-turn defaults report 1.0 across turns while multi-turn metrics flag the failure

  Scenario: Evaluation setup supports adding multi-turn metrics and removing unwanted defaults
    Given an ExperimentMetricSelector initialized with the 4 New Experiment defaults
    When removing 'Safety' and adding 'Agent Multi-Turn Task Success'
    Then the resulting active metric set reflects exact user customization

  Scenario: Registered metrics execute consistently across offline experiments and online monitors
    Given a metric retrieved from MetricRegistry
    When evaluating an offline batch vs an online monitor sample containing the same session
    Then both runs invoke the exact same MetricDefinition and produce identical scores
```
