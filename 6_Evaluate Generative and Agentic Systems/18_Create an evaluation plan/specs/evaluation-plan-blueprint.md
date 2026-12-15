# Spec: Evaluation Plan Governance, `pass^k` Stability, and Agency Gates

## Architecture

```mermaid
flowchart TB
    KPI[1. Org KPIs] --> Goal[2. System Goals] --> Metrics[3. Technical Metrics]
    Metrics --> Plan[Evaluation Plan Spec\n60% Std / 25% Multi-Turn / 15% Edge]
    Plan --> Exec[Run Evaluation Suite + k Trials]
    Exec --> Dist[pass^k & Distribution Stats\nMean / Min / Max / StdDev / Cost]
    Dist --> Gate{Agency-Matched Sign-Off Gate\nAutomated | HITL | HOTL}
    Gate -->|Pass + PO/Lead Sign-Off| Report[Stakeholder Business Impact Report]
    Gate -->|Blocked| Iterate[Tune & Re-Test]
```

## Scenarios

```gherkin
Feature: Evaluation Plan Blueprint, Stratification, pass^k Reliability, and Agency Gates

  Scenario: Validating stratified test suite counts (60% / 25% / 15%) against plan quotas
    Given configs/returns_eval_plan.json specifying 1,200 cases split 60% standard, 25% multi_turn, 15% adversarial
    When validate_stratification checks [720, 300, 180] vs a skewed [1100, 50, 50] suite
    Then [720, 300, 180] passes while [1100, 50, 50] fails stratification compliance

  Scenario: Translating organizational KPIs to measurable metrics and generating stakeholder impact reports
    Given KPI "Resolve 30% of returns within 2h" and CSAT target 4.5
    When building goal translations and comparing against historical human baseline scores
    Then stakeholder report surfaces projected CSAT, historical delta, and operating cost alongside technical scores

  Scenario: Measuring pass^k consistency across k repeated trials exposing intermittent flakiness
    Given 20 scenarios run k=10 times each where 2 scenarios fail inconsistently half the time
    When compute_pass_k_distribution calculates metrics
    Then single_run_pass_rate (~0.95) exceeds strict pass^k (0.90) explicitly exposing flaky scenarios with std-dev

  Scenario: Adapting deployment sign-off gates cleanly to Automated vs HITL vs HOTL agency models
    Given candidate metrics passing core accuracy thresholds
    When evaluated under agency_model="automated" requiring pass^k >= 0.95
    And evaluated under agency_model="hitl" requiring correction_rate <= 0.15 and time_to_decision_s <= 12.0
    And evaluated under agency_model="hotl" requiring non_escalated_audit_pass >= 0.98
    Then each agency model enforces its distinct mandatory checks cleanly

  Scenario: Blocking deployment on any P0 safety/policy defect or missing sign-offs despite > 92% overall
    Given candidate metrics with overall_pass_rate=0.96 and deterministic=0.99
    When p0_defects=1 OR safety_policy_pass_rate=0.98 OR PO/Lead sign-off is False
    Then EvaluationPlanGate rejects deployment blocking release
```
