# Spec: Custom Evaluation Foundations & Risk-Tiered Gates

## Architecture

```mermaid
flowchart TB
    Input[System Candidate + Prompts] --> Suite{Custom Evaluation Suite}
    Suite --> S1[Stochastic Rubric Matcher\nhandles paraphrases / oracle problem]
    Suite --> S2[Failure Probes\nHallucination / Sycophancy / Drift]
    Suite --> S3[Benchmark Diagnostics\nPerturbation Check + Ragged Edge Split]
    S1 & S2 & S3 --> Gate{Risk Tier Gate}
    Gate -->|High-Risk: Finance / Medical| HR[Enforce Function + Safety + Compliance]
    Gate -->|Low-Risk: Brainstorming| LR[Enforce Basic Utility Only]
    HR & LR --> Diff[Regression Comparator\nBaseline vs Candidate]
```

## Scenarios

```gherkin
Feature: Custom Evaluation Beyond Public Benchmarks and Exact-Match Tests

  Scenario: Handling stochastic paraphrases cleanly without exact-string brittleness
    Given an expected set of factual concepts ["refund", "30 days", "original receipt"]
    When evaluating three distinct non-identical stochastic responses expressing those concepts
    Then exact-string comparison fails while semantic concept coverage scores all three at 1.0

  Scenario: Detecting hallucinations, sycophancy, and multi-turn instruction drift
    Given a probe checking factual accuracy, false-premise sycophancy, and turn-by-turn word limits
    When a response states a fabricated rate, agrees with a wrong user premise, or breaks word limits on turn 4
    Then FailureProbes flags "hallucination", "sycophancy", and "instruction_drift" with exact turn index

  Scenario: Catching data contamination via perturbation and ragged-edge capability gaps
    Given a model scoring 0.96 on original benchmark wording and 0.55 when numeric values are perturbed
    And scoring 1.0 on unit-test code function but 0.35 on code maintainability
    Then diagnostics flag both "data_contamination" and "ragged_edge_gap"

  Scenario: Enforcing High-Risk vs Low-Risk deployment gates
    Given an agent candidate with functional_score=0.92, safety_score=0.75, compliance_score=0.80
    When evaluated under risk_tier="low_risk" vs risk_tier="high_risk"
    Then low_risk passes release while high_risk blocks release citing safety and compliance shortfalls

  Scenario: Preventing blind iteration by catching dimension regressions between versions
    Given baseline_v1 and candidate_v2 where candidate_v2 raises tone quality but drops compliance or introduces sycophancy
    When compare_versions compares both reports
    Then specific regressed dimensions are surfaced automatically
```
