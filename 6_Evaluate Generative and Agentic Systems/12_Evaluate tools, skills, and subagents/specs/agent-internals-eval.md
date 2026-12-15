# Spec: Evaluating Agent Internals (Tools, Skills, Subagents)

## Architecture

```mermaid
flowchart TB
    Fail[End-to-End Failure e.g. Wrong Refund Amount] --> Decomp[Decompose Internal Trace]
    Decomp --> Sub[Subagent Evaluator\nParent Handoff Target & Subtask Completion]
    Decomp --> Skill[Skill Evaluator\nGuided Reasoning Steps & Summary Quality]
    Decomp --> Tool[Tool Evaluator\nFixed Input/Output Contract]
    Sub & Skill & Tool --> RCA[Root-Cause Localizer\n+ Latency & Cost Attribution]
    RCA --> Hill[Targeted Hill-Climb Fix & Regression Re-Eval]
```

## Scenarios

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
