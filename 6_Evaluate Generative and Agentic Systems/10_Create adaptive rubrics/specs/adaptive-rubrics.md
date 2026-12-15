# Spec: Adaptive Rubrics & Fixed Meta-Rubric Audit

## Architecture

```mermaid
flowchart TB
    Input[Heterogeneous Input Query / Tool Trace] --> Gen[Adaptive Rubric Generator\nTailored Criteria + Standardized 1..5 Scale]
    Gen --> Meta{Fixed Meta-Rubric Auditor\nIntent Fit / Specificity / No Nonsense / Scale}
    Meta -->|Fail| Reject[Reject / Regenerate Rubric] --> Gen
    Meta -->|Pass| Score[Score Candidate Output or Tool Call]
    Score --> Agg{Aggregate Mode}
    Agg -->|Naive Global Across Domains| Warn[Misleading Blend Warning]
    Agg -->|Domain-Stratified / Per-Tool| Report[Actionable Component & Domain Report]
```

## Scenarios

```gherkin
Feature: Adaptive Rubric Generation, Fixed Meta-Rubric Auditing, and Stratified Aggregation

  Scenario: Generating distinct tailored rubrics for poetry vs code debugging
    Given two sequential requests: "Write a haiku about autumn" and "Debug this Python async deadlock"
    When AdaptiveRubricGenerator generates rubrics for each input
    Then the poetry rubric enforces syllable structure and imagery while the code rubric enforces root-cause diagnosis and deadlock fix

  Scenario: Fixed Meta-Rubric rejects malformed, over-broad, too-narrow, or nonsensical generated rubrics
    Given a FixedMetaRubric requiring 2..5 criteria, prompt intent alignment, standardized 1..5 scale, and zero vague nonsense phrases
    When evaluating an adaptive rubric with nonsensical wording ("vibes match universe") or single-criterion narrowness
    Then FixedMetaRubric rejects the rubric with exact failure codes

  Scenario: Preventing misleading aggregate scores across incompatible domains (poetry vs legal briefs)
    Given scored runs spanning "poetry" (mean 4.8) and "legal_brief" (mean 2.1)
    When aggregate_scores runs in stratified mode vs naive unstratified mode
    Then stratified reporting surfaces distinct per-domain averages while unstratified blending emits a misleading_aggregation warning

  Scenario: Isolating failing internal agent tools during hill climbing
    Given multi-step tool execution traces covering "order_lookup" and "tax_calculator"
    When generating context-adapted per-tool rubrics and grading calls
    Then malfunction analysis pinpoints "tax_calculator" as the lowest-scoring component needing improvement

  Scenario: Choosing Fixed vs Adaptive+MetaRubric based on workflow variability
    Given a narrow compliance pipeline vs an open-ended general assistant and tool debugger
    When recommend_rubric_type evaluates scope variability and longitudinal tracking needs
    Then narrow compliance selects "fixed" while open-ended assistant and tool triage select "adaptive_with_meta_rubric"
```
