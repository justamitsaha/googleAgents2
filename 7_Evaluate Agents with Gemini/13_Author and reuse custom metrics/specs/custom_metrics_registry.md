# Spec: Custom Metric Authoring, Mixing, Reuse, and Safe Duplication

## Architecture

```mermaid
flowchart TB
    Need[New Criterion Needed] --> Decide{Objective Code Check Possible?}
    Decide -->|Yes| Code[Custom Code Metric\nDeterministic Python Check]
    Decide -->|No - Judgment Call| LLM[Custom LLM Metric\nSample Template -> Rubric + Rating Ladder]
    Code --> Reg[Metric Registry]
    LLM --> Reg
    Reg -->|Mix Both in Single Run| Offline[Offline Experiment]
    Reg -->|Reuse Same Definition| Monitor[Online Monitor]
    Reg -->|Need Variant Without Breaking Runs| Dup[Duplicate Metric -> New Variant Name]
```

## Scenarios

```gherkin
Feature: Custom LLM and Code Metric Authoring, Reuse, and Safe Duplication

  Scenario: Objective deterministic checks select Custom Code metrics while subjective checks select Custom LLM
    Given two requirements: verifying JSON keys in tool outputs and grading calm empathy under pressure
    When querying recommend_custom_metric_kind for each criterion
    Then structured tool keys map to custom_code while tone empathy maps to custom_llm

  Scenario: Sample template generates editable starter Custom LLM rubric with named criteria and rating ladder
    Given a caller requesting a Sample starter template for 'support_tone'
    When customizing its instruction and named criteria before registering
    Then the CustomLLMMetric retains an explicit rating-score ladder and customized guidance

  Scenario: Registry mixes Custom Code and Custom LLM metrics seamlessly in one evaluation
    Given a ReusableMetricRegistry holding both a CustomCodeMetric and a CustomLLMMetric
    When evaluating a support trace across both offline and online monitor targets
    Then both targets run the exact same mixed metric definitions cleanly

  Scenario: In-use metrics block in-place mutation and require safe duplication for variants
    Given a registered metric referenced by an active Online monitor
    When attempting to mutate the metric in place vs duplicating it as 'support_tone_v2'
    Then RuntimeError protects the original metric while duplicate_metric creates an editable variant

  Scenario: Custom code metrics fail deterministically when tool payload structure is missing keys
    Given a CustomCodeMetric requiring 'ticket_id' and 'status' keys in tool_output
    When grading valid vs malformed tool responses
    Then malformed payloads deterministically score 0.0 and compliant payloads score 1.0
```
