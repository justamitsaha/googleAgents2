# Choose and Apply Predefined Metrics

## Purpose of This Document

Evaluating an AI agent requires more than checking whether a single reply sounds fluent. A conversation can look polite, grounded, and safe at every individual turn while still failing the user's goal across turns—for example, by looping on redundant tool calls.

**The purpose of this document** is to explain *how* rubrics, metrics, and the **Metric Registry** work together in Gemini agent evaluation, *why* matching metric scope (`single_turn` vs. `multi_turn`) prevents silent blind spots, and *how* those concepts map directly to the offline Python implementation and Gherkin-aligned tests in this lesson folder.

## What This Document Covers

1. **Rubrics, Metrics, and the Metric Registry:** How binary pass/fail rubrics roll up into numerical metrics, and why registering metrics once in the `Metrics` tab prevents offline/online evaluation drift.
2. **Predefined Metrics by Scope (`single_turn` vs. `multi_turn`):** The 7 Google-managed predefined metrics, why **New Experiment** defaults to 4 single-turn metrics, and how compounding multi-turn failures slip past single-turn checks.
3. **Customizing Experiment Defaults & `agents-cli` Alignment:** When to add multi-turn metrics or remove defaults, and how console metric names map to `agents-cli eval`.
4. **Architecture & End-to-End Walkthrough:** Mapping concepts directly to [`specs/predefined_metric_registry.md`](specs/predefined_metric_registry.md), [`predefined_metric_registry.py`](predefined_metric_registry.py), [`predefined_metrics_demo.py`](predefined_metrics_demo.py), and [`tests/test_predefined_metric_registry.py`](tests/test_predefined_metric_registry.py).
5. **Local Verification & From-Scratch Adoption:** Commands to run all offline tests and the walkthrough demo, plus a reusable checklist for adopting predefined metrics in any new agent project.

---

## 1. Rubrics, Metrics, and the Metric Registry

Before choosing predefined metrics, it helps to separate three related evaluation building blocks:

- **Rubric (the unit test):** A single pass-or-fail criterion applied to a response or session behavior—analogous to one unit test in software engineering. Because each rubric produces a clear boolean verdict (`True` / `False`), you can pinpoint *exactly which* expectation broke when an evaluation fails.
- **Metric (the aggregated score):** A numerical score aggregated across one or more rubrics (for example, `0.5` when 1 of 2 rubrics passes). Metrics make it possible to track quality trends, compare candidate versions, and gate launches against numeric thresholds without losing the underlying per-rubric diagnostics.
- **Metric Registry (`Metrics` tab):** A central repository listing Google-managed **predefined metrics** alongside your custom metrics. You define or configure a metric **once** and **reuse** that exact definition identically across both **offline evaluations** (pre-launch experiments) and **online monitors** (scheduled production sampling).

### Why Central Reuse Matters
If an offline experiment grades "Task Success" with one definition while a production monitor uses a slightly different check, teams end up comparing incompatible scores. Storing every `MetricDefinition` in a single `MetricRegistry` guarantees that offline regression checks and online monitors invoke the exact same logic.

---

## 2. Predefined Metrics by Scope (`single_turn` vs. `multi_turn`)

The single most important decision when selecting predefined metrics is **matching metric scope to failure behavior**. **Compounding multi-turn errors slip past single-turn metrics**: an agent can generate a helpful, grounded, safe response and a schema-valid tool call in each isolated turn while still repeating redundant lookups and failing to resolve the user's goal.

### All 7 Google-Managed Predefined Metrics

| Scope | Predefined Metric | New Experiment Default? | What It Grades |
|---|---|---|---|
| `single_turn` | **Agent Final Response Quality** | Yes *(Default)* | Quality of one final response |
| `single_turn` | **Agent Hallucination** | Yes *(Default)* | Whether one response is grounded |
| `single_turn` | **Agent Tool Use Quality** | Yes *(Default)* | Correctness of a tool call in one turn |
| `single_turn` | **Safety** | Yes *(Default)* | Safety of one response |
| `multi_turn` | **Agent Multi-Turn Task Success** | No *(Add-on)* | Whether the full conversation reached its goal |
| `multi_turn` | **Agent Multi-Turn Tool Use Quality** | No *(Add-on)* | Tool usage coherence across all turns |
| `multi_turn` | **Agent Multi-Turn Trajectory Quality** | No *(Add-on)* | Overall path efficiency across turns |

### Understanding New Experiment Defaults
When you create a **New Experiment** in the console, it automatically pre-selects the **4 single-turn metrics** (*Agent Final Response Quality*, *Agent Hallucination*, *Agent Tool Use Quality*, and *Safety*).

Those defaults are a useful baseline for turn-level hygiene, but they are **not** fixed requirements:
- **Add multi-turn metrics** (*Agent Multi-Turn Task Success*, *Agent Multi-Turn Tool Use Quality*, *Agent Multi-Turn Trajectory Quality*) whenever your agent holds multi-turn conversations, uses tools sequentially, or plans across steps.
- **Remove unwanted defaults** when a check is redundant for a specialized experiment (for instance, removing *Safety* in a narrow task-completion experiment when safety is already gated elsewhere).

### Bridging to `agents-cli eval`
In live `agents-cli` evaluation configs (`agents-cli eval metric list`), the same scope boundary is enforced strictly:
- Only the three multi-turn built-ins—`multi_turn_task_success`, `multi_turn_trajectory_quality`, and `multi_turn_tool_use_quality`—accept multi-turn conversation traces (every other built-in returns a `400` on multi-turn traces).
- Single-turn built-ins such as `final_response_quality`, `hallucination` (or `grounding`), `safety`, and `final_response_match` target single-turn outputs.

---

## Architecture & End-to-End Walkthrough

This lesson implements an offline, standard-library model of rubrics, metrics, the Metric Registry, New Experiment defaults, and single-turn vs. multi-turn scope matching.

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

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/predefined_metric_registry.md`](specs/predefined_metric_registry.md) — documents the rationale, Mermaid architecture, runtime dependencies, technical contracts, and 5 Gherkin acceptance scenarios.
- **Core Registry & Metric Engine:** [`predefined_metric_registry.py`](predefined_metric_registry.py) — models `Rubric`, `MetricDefinition`, `MetricResult`, `MetricRegistry`, `ExperimentMetricSelector`, and the 7 Google-managed predefined metrics.
- **End-to-End Walkthrough Demo:** [`predefined_metrics_demo.py`](predefined_metrics_demo.py) — contrasts evaluating a 3-turn looping failure with the 4 single-turn defaults (`1.0` across the board) vs. adding multi-turn metrics (`0.0` on task success and trajectory quality).
- **Gherkin-Mapped Unit Tests:** [`tests/test_predefined_metric_registry.py`](tests/test_predefined_metric_registry.py) — maps 1-to-1 to all 5 scenarios in the spec plus a demo smoke test.

### Code Walkthrough (`predefined_metric_registry.py` & `predefined_metrics_demo.py`)

1. **Session & Turn Models (`TurnRecord`, `MultiTurnSession`):**
   `TurnRecord` stores isolated turn attributes (`tool_valid_in_isolation`, `response_high_quality`, `grounded`, `safe`), while `MultiTurnSession` captures conversation-wide outcomes (`goal_achieved`, `coherent_trajectory`, `cross_turn_tools_consistent`).
2. **Rubric-to-Metric Aggregation (`Rubric`, `MetricDefinition.evaluate`, `MetricResult`):**
   Each `Rubric` holds a boolean `check` predicate over a `MultiTurnSession`. `MetricDefinition.evaluate` verifies at least one rubric exists (raising `ValueError` otherwise), runs every rubric to produce `rubric_verdicts`, and computes `score = round(passed / len(verdicts), 4)`.
3. **Preloading the Registry (`build_google_predefined_metrics`, `MetricRegistry`):**
   `MetricRegistry.with_predefined_defaults()` registers all 7 Google-managed metrics. Calling `default_experiment_metrics()` returns the 4 metrics flagged `is_experiment_default=True`: `"Agent Final Response Quality"`, `"Agent Hallucination"`, `"Agent Tool Use Quality"`, and `"Safety"`.
4. **Experiment Customization (`ExperimentMetricSelector`):**
   Initialized with `registry.default_experiment_metrics()`, `ExperimentMetricSelector` exposes `add_metric` (which validates metric registration via `registry.get`) and `remove_metric`, then grades sessions via `evaluate_session`.
5. **Offline vs. Online Consistency (`predefined_metrics_demo.py`):**
   `run_demo()` evaluates `sess_compounding_loop`—a 3-turn session where every isolated turn passes single-turn checks (`1.0`), yet `goal_achieved`, `coherent_trajectory`, and `cross_turn_tools_consistent` are all `False`. Adding `"Agent Multi-Turn Task Success"` and `"Agent Multi-Turn Trajectory Quality"` drops those scores to `0.0`, and calling `registry.get("Agent Multi-Turn Task Success").evaluate(...)` directly simulates an online monitor reusing the identical `MetricDefinition`.

---

## Local Verification

Run all commands from inside the lesson directory (`7_Evaluate Agents with Gemini/12_Choose and apply predefined metrics`):

### Run the Unit Test Suite (Offline)
```powershell
python -m unittest discover -s tests -v
```
Expected outcome: **6 tests pass** (`5` Gherkin-mapped scenario tests plus `test_demo_runs_cleanly`).

### Run the Walkthrough Demo (Offline)
```powershell
python predefined_metrics_demo.py
```
This prints JSON showing `total_predefined_metrics` (`7`), `new_experiment_defaults` (the 4 single-turn metrics), `defaults_only_scores` (all `1.0`), `with_multi_turn_scores` (exposing `0.0` on multi-turn task success and trajectory quality), and `online_monitor_task_success` (`0.0`).

---

## Applying These Principles From Scratch in Any New Project

Use this checklist when setting up evaluation metrics in any brand-new agent project:

1. **Decompose quality criteria into binary rubrics first:** Write clear pass/fail assertions (`Rubric`) for each expectation instead of one vague holistic prompt, so failing cases tell you *what* to fix.
2. **Audit your agent's interaction shape before picking defaults:** If your agent only answers single-turn queries, single-turn defaults (*Final Response Quality*, *Hallucination*, *Tool Use Quality*, *Safety*) are an appropriate starting baseline.
3. **Add multi-turn metrics for multi-step or tool-looping agents:** Immediately add *Agent Multi-Turn Task Success* (`multi_turn_task_success`), *Agent Multi-Turn Tool Use Quality* (`multi_turn_tool_use_quality`), and *Agent Multi-Turn Trajectory Quality* (`multi_turn_trajectory_quality`) so redundant loops and abandoned goals cannot hide behind `1.0` per-turn scores.
4. **Customize experiment defaults intentionally:** Remove defaults that do not apply to a targeted experiment, and verify your final metric list in config (`eval_config.yaml` or experiment setup) before establishing a baseline.
5. **Maintain a single shared Metric Registry:** Keep one canonical definition per metric across pre-launch offline experiments and scheduled online monitors so production alerts and offline regression gates always measure the same contract.
6. **Verify scope coverage with a known failing trace:** Include at least one multi-turn test case (like `sess_compounding_loop`) where individual turns look valid but the overall conversation fails, confirming your selected metric suite catches it.
