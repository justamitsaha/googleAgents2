# Spec: Evaluating Agent Internals (Tools, Skills, Subagents)

## 1. Background ("Why")

End-to-end evaluation tells you **whether** an agent failed (for example, reporting the wrong refund amount), but during iterative **hill climbing** it does not tell you **why** the failure occurred or which architectural layer consumed latency and cost. Without component-level visibility, teams often edit system prompts blindly when the real bug sits in a broken tool schema or a misrouted subagent handoff.

Evaluating internal components requires matching the check to each layer's abstraction level:

1. **Tool Layer (Deterministic Boundary):** Tools are programmatic functions enforcing fixed input and output rules (such as an order lookup API expecting `customer_id: str` and returning `order_ids: list` and `order_total: float`). Deterministic type and schema assertions must run at the Tool boundary **first** so missing inputs, runtime errors, or malformed outputs are never misattributed to downstream LLM reasoning.
2. **Skill Layer (Guided Reasoning Workflow):** Skills are functional capabilities guiding model reasoning and optional tool usage (such as `customer_order_retrieval` instructing `search_order_db` -> `check_order_status` -> `summarize_refund`). Skill evaluation verifies that required reasoning steps were executed and a non-empty summary was produced.
3. **Subagent Layer (Delegation & Handoff):** Subagents are specialized child agents delegated a bounded subtask by a parent orchestrator. Subagent evaluation verifies that control was routed to the intended specialist and that its returned payload contains the expected subtask keys.

Pairing root-cause isolation with per-component latency (`latency_ms`) and cost (`cost_usd`) attribution ensures fixes target the faulty layer, measure optimization tradeoffs quantitatively, and confirm via hill-climb comparison that fixing one layer causes zero regressions in sibling components.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Fail["End-to-End Failure (e.g., Wrong Refund Amount)"] --> Decomp["Decompose Internal Trace"]
    Decomp --> Sub["Subagent Evaluator\nParent Handoff Target & Subtask Completion"]
    Decomp --> Skill["Skill Evaluator\nGuided Reasoning Steps & Summary Quality"]
    Decomp --> Tool["Tool Evaluator\nFixed Input/Output Contract"]
    Sub & Skill & Tool --> RCA["Root-Cause Localizer\n+ Latency & Cost Attribution"]
    RCA --> Hill["Targeted Hill-Climb Fix & Regression Re-Eval"]
```

---

## 3. Pinned Versions & Dependencies

This lesson's offline diagnostic engine is implemented purely with the Python standard library so all unit tests and demo traces execute deterministically without external network calls or LLM API credentials.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `dataclasses`, `json`, `pathlib`, `unittest`, and PEP 604 `X | Y` type unions).
- **External Runtime Dependencies:** None (offline standard-library trace evaluation).
- **Course Ecosystem Alignment (for live ADK / `agents-cli` projects):** `google-adk` (ADK 2.0 conventions) and `google-agents-cli` (`1.18.0`; `agents-cli eval run` with `multi_turn_tool_use_quality`, `multi_turn_trajectory_quality`, and `multi_turn_task_success`).

---

## 4. Technical Design

### 4.1 Trace & Contract Data Models (`agent_internals_eval.py`)

All trace spans, contract specs, and component results are modeled as frozen dataclasses:

- `ToolSpan(tool_name, inputs, outputs, latency_ms, cost_usd, error=None)`: captures programmatic tool execution, I/O dictionaries, operational cost/latency, and optional runtime error string.
- `SkillSpan(skill_name, executed_steps, summary_text, latency_ms, cost_usd)`: captures the skill identifier, tuple of executed reasoning step names, final summary text, and operational telemetry.
- `SubagentSpan(parent_agent, delegated_subagent, subtask_goal, returned_result, latency_ms, cost_usd)`: captures parent-to-child delegation routing, subtask intent, returned result dictionary, and operational telemetry.
- `ComponentSpec(...)`: defines the single contract evaluated across all three layers:
  - `expected_subagent` (`str`) and `expected_subtask_keys` (`tuple[str, ...]`)
  - `expected_skill_name` (`str`) and `required_skill_steps` (`tuple[str, ...]`)
  - `expected_tool_name` (`str`), `required_tool_inputs` (`dict[str, type]`), and `required_tool_outputs` (`dict[str, type]`)
  - `expected_refund_amount` (`float`)
- `EndToEndTrace(trace_id, reported_refund_amount, subagent_span, skill_span, tool_span)`: bundles an execution's final outcome with its three internal spans.
- `ComponentEvalResult(layer, passed, reason, latency_ms, cost_usd)`: standardized per-layer outcome where `layer` is `"tool"`, `"skill"`, or `"subagent"`.

### 4.2 Component Evaluators & Contract Invariants

1. **Typed Contract Helper (`_check_typed_fields(data, rules)`):**
   - Verifies every required key exists in `data` (`"Missing key '<key>'"` if absent).
   - Enforces strict `bool` checks when `expected_t is bool`.
   - Enforces numeric `(int, float)` checks while rejecting `bool` when `expected_t in (float, int)`.
   - Falls back to `isinstance(val, expected_t)` for other types (e.g., `str`, `list`).
2. **Tool Evaluator (`evaluate_tool_component(span, spec)`):**
   - Checks in order: `span.tool_name != spec.expected_tool_name` -> `span.error` truthy -> `_check_typed_fields(span.inputs, spec.required_tool_inputs)` (`"Input contract violation: ..."`) -> `_check_typed_fields(span.outputs, spec.required_tool_outputs)` (`"Output contract violation: ..."`).
   - Rejects fixed input contract violations at the boundary before any downstream skill analysis.
3. **Skill Evaluator (`evaluate_skill_component(span, spec)`):**
   - Checks `span.skill_name != spec.expected_skill_name`.
   - Computes `missing = [step for step in spec.required_skill_steps if step not in span.executed_steps]` and fails if any required step was skipped.
   - Fails if `not span.summary_text.strip()`.
4. **Subagent Evaluator (`evaluate_subagent_component(span, spec)`):**
   - Checks `span.delegated_subagent != spec.expected_subagent` (`"Misrouted delegation ..."`).
   - Checks that every key in `spec.expected_subtask_keys` is present in `span.returned_result`.

### 4.3 Root-Cause Isolation, Attribution & Hill-Climb Comparison (`RootCauseDiagnosticRunner`)

1. **`diagnose(trace, spec) -> dict[str, Any]`** *(implements the Gherkin `evaluate_trace` behavior)*:
   - Evaluates `sub_res`, `skill_res`, and `tool_res`.
   - Computes `end_to_end_ok`: `trace.reported_refund_amount is not None`, `abs(trace.reported_refund_amount - spec.expected_refund_amount) < 1e-6`, and all three layer checks passed.
   - Assigns `fault_layer` using deterministic priority order:
     1. `"subagent"` if `not sub_res.passed` (misrouted delegation or missing subtask output)
     2. `"tool"` if `not tool_res.passed` (deterministic I/O or runtime failure before blaming downstream skill synthesis)
     3. `"skill"` if `not skill_res.passed` (skipped reasoning step or missing summary)
     4. `"synthesis"` if all three layers passed yet `reported_refund_amount` still mismatches `expected_refund_amount`
     5. `"none"` when `end_to_end_ok` is `True`
   - Aggregates `total_latency_ms` (`round(..., 2)`) and `total_cost_usd` (`round(..., 6)`), and produces `component_attribution` with per-layer `latency_ms`, `latency_pct` (`round(..., 1)`), `cost_usd`, `cost_pct` (`round(..., 1)`), and `passed` (guarding division by zero with `max(total_*, 1e-9)`).
2. **`compare_hill_climb(*, baseline_diag, improved_diag) -> dict[str, Any]`** *(implements the Gherkin `compare_component_hill_climb` behavior)*:
   - Iterates over `("subagent", "skill", "tool")` comparing `passed` flags from `baseline_diag` to `improved_diag`.
   - Records `fixed_layers` (`not b_ok and i_ok`) and `regressed_layers` (`b_ok and not i_ok`).
   - Returns `end_to_end_recovered` (`not baseline_diag["end_to_end_passed"] and improved_diag["end_to_end_passed"] and not regressions`) and `latency_delta_ms` (`round(improved - baseline, 2)`).

*(Note on Gherkin nomenclature: `evaluate_trace`, `compare_component_hill_climb`, and `ToolInvocation` in Section 5 correspond directly to `RootCauseDiagnosticRunner.diagnose`, `RootCauseDiagnosticRunner.compare_hill_climb`, and `ToolSpan` in `agent_internals_eval.py`.)*

---

## 5. Gherkin Scenarios

```gherkin
Feature: Evaluating Tools, Skills, and Subagents for Root-Cause Isolation

  Scenario: Validating Tool fixed I/O contracts, Skill reasoning steps, and Subagent delegation
    Given an end-to-end trace containing a Subagent handoff, a Skill step sequence, and a Tool I/O call
    When all three layers conform to expected delegation target, required workflow steps, and fixed I/O rules
    Then evaluate_trace reports all three components passing with zero root-cause errors

  Scenario: Pinpointing whether an end-to-end refund error stems from a Tool, Skill, or Subagent
    Given three failing end-to-end refund traces with identical symptoms (wrong final refund)
    When Trace A violates Tool output schema, Trace B skips the Skill's "check_order_status" step, and Trace C hands off to the wrong Subagent
    Then RootCauseDiagnosticRunner classifies fault_layer cleanly as "tool", "skill", and "subagent" respectively

  Scenario: Attributing latency and cost per component during hill climbing
    Given trace spans carrying latency_ms and cost_usd across subagent, skill, and tool calls
    When RootCauseDiagnosticRunner summarizes operational attribution
    Then total and percentage latency/cost shares per component are reported accurately

  Scenario: Measuring targeted hill-climb improvements without sibling component regressions
    Given a baseline trace failing at the "skill" layer and a fixed trace adding the missing reasoning step
    When compare_component_hill_climb evaluates baseline vs fixed
    Then skill_pass_rate and end_to_end_pass improve while tool and subagent remain non-regressed

  Scenario: Rejecting fixed input contract violations at the Tool boundary first
    Given a ToolInvocation missing required "customer_id" input parameter
    When evaluate_tool_component runs
    Then it flags an explicit input contract failure before blaming downstream skill synthesis
```
