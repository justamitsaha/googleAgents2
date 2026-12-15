# Spec: Scaling Evaluation with Bias-Mitigated & Calibrated Autoraters

## Architecture

```mermaid
flowchart TB
    Task[Eval Need] --> Tree{5-Step Method Selector}
    Tree -->|Programmatic check exists| Det[Deterministic Checks]
    Tree -->|Small one-off| One[One-Time Eval]
    Tree -->|Affordable & timely| Hum[Human Computation]
    Tree -->|High scale / Online prod| Auto[Calibrated Autorater]

    Auto --> Rub[Objective Rubric + Default Temp > 0]
    Rub --> Mit[Bias Mitigations\nPosition Swap + Verbosity Penalty + Panel]
    Mit --> Cal{Human Agreement >= Min\n& Judge Alignment >= Min?}
    Cal -->|No| Fix[Refine Rubric / Restrict Scope]
    Cal -->|Yes| Scale[Approved Scaled Evaluation]
```

## Scenarios

```gherkin
Feature: Autorater Decision Routing, Bias Mitigation, Calibration, and Self-Consistency

  Scenario: Choosing the right evaluation method via the 5-step decision tree
    Given candidate workloads ranging from JSON schema checks to live production drift monitoring
    When choose_evaluation_method evaluates deterministic availability, prod monitoring, scale, budget, and timeline
    Then JSON checks route to "deterministic_checks" and anti-pattern tasks reject autoraters
    And affordable slow-unbounded production tasks route cleanly to "autorater"

  Scenario: Mitigating position bias through bidirectional position swapping
    Given a pairwise judge that systematically picks slot 1 regardless of quality
    When evaluating output A vs output B using both (A, B) and (B, A) orderings
    Then position swap detects the order flip and neutralizes the bias into a fair tie instead of false preference

  Scenario: Countering verbosity bias and self-preference bias via penalties and multi-model panels
    Given a bloated verbose fluff response vs a concise accurate response, plus sibling model preference
    When verbosity_penalty_weight and multi-model family voting are active
    Then concise accuracy wins over bloated fluff and panel majority overrides single-family self-preference

  Scenario: Enforcing 5-step human-autorater calibration and blocking temperature=0
    Given a JudgeConfig with temperature=0.0
    Then validation raises ValueError protecting alignment and self-consistency accuracy
    When human annotators have low agreement on the rubric OR autorater alignment misses target
    Then calibration rejects deployment until human agreement and alignment thresholds pass

  Scenario: Running 5-to-10x self-consistency checks when human baselines are unavailable
    Given an autorater executing 6 repeated default-temperature evaluations on a fixed sample set
    When repeated ratings stabilize cleanly above min_consistency
    Then self-consistency approves the rubric whereas unstable variance flags rubric ambiguity
```
