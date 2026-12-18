# Evaluating Tools, Skills, and Subagents

## Purpose of This Document

This guide explains why evaluating only an agent's final answer is insufficient during **hill climbing**, how to decompose agent internals into **Tools**, **Skills**, and **Subagents** with layer-appropriate assertions, and how the offline diagnostic engine in this lesson isolates root causes and attributes latency and cost across components.

## What This Document Covers

- **Why Component-Level Evaluation Exists:** Moving from knowing *whether* an end-to-end run failed to pinpointing *which* internal layer failed and what it cost.
- **Tools, Skills, and Subagents Defined:** Clear architectural boundaries and the evaluation method suited to each abstraction level.
- **Root-Cause Isolation & Operational Attribution:** Why deterministic tool contracts are checked before skill synthesis, how per-layer latency/cost shares guide optimization tradeoffs, and how hill-climb comparisons prevent sibling regressions.
- **Architecture & End-to-End Walkthrough:** Connecting the concepts directly to the lesson's specification, Python implementation, demo trace, and Gherkin-aligned unit tests.
- **Local Verification & From-Scratch Adoption:** Offline test/demo commands and a step-by-step checklist for adding component-level diagnostics to any new agent project.

---

## Why Component-Level Evaluation Matters During Hill Climbing

End-to-end evaluation tells you **whether** an agent succeeded or failed—for instance, a customer-support agent returned a refund of `\$100` instead of the policy-adjusted `\$85`. While end-to-end pass/fail gates are essential before launch, they do not tell you **why** the refund was wrong or **where** to intervene.

When a single end-to-end symptom can stem from three completely different layers, guessing blindly wastes iterations:
- Tweaking the skill prompt will not fix an API tool that stopped returning `order_total`.
- Rewriting a database tool will not fix a parent orchestrator that routed the request to `shipping_faq_agent` instead of `refund_specialist_agent`.
- Replacing a fast, cheap tool will barely move latency if `48.8%` of total execution time sits inside the skill's multi-step LLM reasoning.

Evaluating internal components alongside end-to-end outcomes gives teams two capabilities during **hill climbing**:
1. **Root-cause isolation:** Pinpoint the exact failing layer before editing prompts or code.
2. **Latency and cost attribution:** Quantify per-tool, per-skill, and per-subagent overhead to make informed optimization tradeoffs.

---

## Defining Tools, Skills, and Subagents

To evaluate each layer accurately, match the verification method to the component's abstraction level:

| Layer | Definition & Role | Example in Refund Flow | Matching Evaluation Strategy |
|---|---|---|---|
| **Tool** | Programmatic function enforcing fixed input and output rules | `order_lookup_api` taking `customer_id: str` and returning `order_ids: list` and `order_total: float` | **Deterministic schema/I/O assertions:** exact tool name, zero runtime errors, required typed input/output keys, bounded latency/cost |
| **Skill** | Functional capability guiding model reasoning and optionally invoking tools | `customer_order_retrieval` instructing `search_order_db` -> `check_order_status` -> `summarize_refund` | **Workflow & outcome checks:** verify required reasoning steps executed and a non-empty summary was produced |
| **Subagent** | Specialized child agent delegated control by a parent agent to complete a bounded subtask | Parent `support_root` delegating to `refund_specialist_agent` | **Delegation & handoff checks:** verify parent routed to the right specialist with expected subtask output keys |

*(In live ADK / `google-agents-cli` workflows, built-in metrics such as `multi_turn_tool_use_quality`, `multi_turn_trajectory_quality`, and `multi_turn_task_success` complement these deterministic layer checks—using rubric grading rather than brittle exact tool-call sequence matching when agents legitimately reorder steps.)*

---

## Root-Cause Isolation & Attribution Strategy

When multiple spans appear in a single trace, evaluation order matters. If a tool fails its input or output contract, downstream skill synthesis will naturally produce bad numbers or apologies—blaming the skill for a broken tool leads to unnecessary prompt churn.

Therefore, root-cause localization follows a clear priority order:
1. **Check Subagent delegation first:** Did the parent orchestrator hand off to the right specialized subagent and receive the expected subtask keys? If not, classify `fault_layer = "subagent"`.
2. **Check Tool contracts next:** Did the tool run error-free with valid input types and output types? Rejecting a missing `customer_id` or missing `order_total` at the tool boundary flags `fault_layer = "tool"` *before* blaming downstream skill synthesis.
3. **Check Skill reasoning third:** Did the skill execute every required reasoning step (such as `check_order_status`) and emit a non-empty summary? If not, classify `fault_layer = "skill"`.
4. **Check final synthesis:** If all three layers satisfied their contracts yet the final reported amount still disagrees with the expected value, classify `fault_layer = "synthesis"`.

Once a targeted fix is applied (for example, updating a skill prompt so `check_order_status` is no longer skipped), **hill-climb regression comparison** checks every sibling layer (`subagent`, `skill`, `tool`) to verify that fixing `skill` recovered end-to-end correctness with zero regressions elsewhere.

---

## Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Fail["End-to-End Failure (e.g., Wrong Refund Amount)"] --> Decomp["Decompose Internal Trace"]
    Decomp --> Sub["Subagent Evaluator\nParent Handoff Target & Subtask Completion"]
    Decomp --> Skill["Skill Evaluator\nGuided Reasoning Steps & Summary Quality"]
    Decomp --> Tool["Tool Evaluator\nFixed Input/Output Contract"]
    Sub & Skill & Tool --> RCA["Root-Cause Localizer\n+ Latency & Cost Attribution"]
    RCA --> Hill["Targeted Hill-Climb Fix & Regression Re-Eval"]
```

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/agent-internals-eval.md`](specs/agent-internals-eval.md) — defines the Why, Mermaid architecture, pinned runtime assumptions, technical contracts, and 5 Gherkin acceptance scenarios.
- **Component Diagnostic Engine:** [`agent_internals_eval.py`](agent_internals_eval.py) — offline span models, layer evaluators, root-cause localizer, latency/cost attribution, and hill-climb comparator.
- **Offline Walkthrough Demo:** [`internals_eval_demo.py`](internals_eval_demo.py) — reproduces three identical-symptom refund failures across Tool, Skill, and Subagent layers plus a verified hill-climb recovery.
- **Gherkin-Mapped Unit Tests:** [`tests/test_agent_internals_eval.py`](tests/test_agent_internals_eval.py) — 6 `unittest` test cases covering every Gherkin scenario and the demo script.

### Code Walkthrough (`agent_internals_eval.py`)

1. **Trace Spans & Contract Spec (`ToolSpan`, `SkillSpan`, `SubagentSpan`, `ComponentSpec`, `EndToEndTrace`):**
   Frozen dataclasses capture the runtime inputs, outputs, reasoning steps, delegation targets, `latency_ms`, and `cost_usd` for each layer alongside `ComponentSpec` expectations.
2. **Deterministic Tool Contract Evaluation (`evaluate_tool_component`, `_check_typed_fields`):**
   Verifies `tool_name == spec.expected_tool_name`, ensures `span.error` is absent, and enforces typed input and output rules via `_check_typed_fields` (including strict `bool` vs. numeric `int`/`float` separation so booleans never pass numeric checks).
3. **Skill & Subagent Evaluators (`evaluate_skill_component`, `evaluate_subagent_component`):**
   `evaluate_skill_component` verifies `skill_name`, checks that every step in `spec.required_skill_steps` appears in `span.executed_steps`, and requires non-empty `summary_text`. `evaluate_subagent_component` checks `delegated_subagent == spec.expected_subagent` and ensures all `expected_subtask_keys` exist in `returned_result`.
4. **Root-Cause Localizer & Attribution (`RootCauseDiagnosticRunner.diagnose`):**
   Runs all three evaluators, checks `end_to_end_ok` (`abs(reported_refund_amount - expected_refund_amount) < 1e-6` plus all three layers passing), assigns `fault_layer` in priority order (`"subagent"` -> `"tool"` -> `"skill"` -> `"synthesis"` -> `"none"`), and calculates `total_latency_ms`, `total_cost_usd`, and per-layer `latency_pct` / `cost_pct`.
5. **Regression-Free Hill Climbing (`RootCauseDiagnosticRunner.compare_hill_climb`):**
   Compares `baseline_diag` against `improved_diag` across `("subagent", "skill", "tool")`, reporting `fixed_layers`, `regressed_layers`, `end_to_end_recovered`, and `latency_delta_ms`.

### Walkthrough Trace (`internals_eval_demo.py` & `tests/test_agent_internals_eval.py`)

Running [`internals_eval_demo.py`](internals_eval_demo.py) constructs four traces against `expected_refund_amount = 85.0`:
- `trace-tool-bug`: omits `order_total` from `order_lookup_api` outputs -> `tool_bug_fault_layer: "tool"`.
- `trace-skill-bug`: skips `check_order_status` and reports `\$100` instead of `\$85` -> `skill_bug_fault_layer: "skill"`.
- `trace-subagent-bug`: routes to `shipping_faq_agent` instead of `refund_specialist_agent` -> `subagent_bug_fault_layer: "subagent"`.
- `trace-fixed`: restores `check_order_status` -> `fixed_end_to_end_passed: true`, latency attributed at `37.2%` subagent / `48.8%` skill / `14.0%` tool, and `compare_hill_climb` against the skill-bug baseline shows `fixed_layers: ["skill"]`, `regressed_layers: []`, `end_to_end_recovered: true`, and `latency_delta_ms: -10.0`.

[`tests/test_agent_internals_eval.py`](tests/test_agent_internals_eval.py) maps 1-to-1 to the five Gherkin scenarios in [`specs/agent-internals-eval.md`](specs/agent-internals-eval.md) plus a smoke test calling `run_demo()`.

---

## Local Verification

Run the offline unit test suite and demo script from inside this lesson directory (no external network access or LLM credentials required):

```powershell
python -m unittest discover -s tests -v
python internals_eval_demo.py
```

---

## Applying These Principles From Scratch in Any New Project

1. **Instrument Every Span With Layer Metadata:** Emit structured trace spans tagging `subagent`, `skill`, and `tool` boundaries with `latency_ms`, `cost_usd`, inputs, outputs, and executed reasoning steps.
2. **Enforce Deterministic Contracts at Tool Boundaries First:** Write explicit schema/type assertions for every tool's required inputs and outputs so bad parameters or upstream API changes fail loudly at the tool layer before blaming prompts.
3. **Evaluate Skills by Required Milestones, Not Brittle Text:** Assert that key skill reasoning milestones (e.g., policy checks or eligibility verification) occurred and produced a structured summary, allowing valid variations in phrasing or step ordering.
4. **Verify Subagent Routing & Handoff Schemas:** Assert that parent orchestrators select the expected specialist subagent and receive all required subtask keys back across the boundary.
5. **Gate Hill-Climb Edits on Sibling Non-Regression & Cost/Latency Attribution:** Before accepting any prompt, tool, or routing change, diff per-layer pass rates and latency/cost shares against the baseline so fixing one component never breaks another.
