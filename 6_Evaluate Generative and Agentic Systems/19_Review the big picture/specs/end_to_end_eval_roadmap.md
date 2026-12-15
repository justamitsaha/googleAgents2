# Spec: Nine-Step Evaluation Roadmap & Three-Tier Evaluator Funnel

## Architecture

```mermaid
flowchart TB
    S12[Steps 1-2: Translate KPIs + Vibe Out & Plan v1] --> S3[Step 3: Human Gold Baseline]
    S3 --> Funnel
    subgraph Funnel[Three-Tier Evaluation Hierarchy]
        T1[Step 4: Deterministic Filter\nToken Bounds / Regex / Schema] -->|Passes Filter| T2[Step 5-6: Rubric + Human Calibration]
        T1 -->|Fails Cheap Check| Reject[Drop Before Expensive Judge Call]
        T2 -->|Calibrated >= Threshold| Scale[Scaled Autoraters]
    end
    Scale --> S78[Steps 7-8: Trajectory Internals + Synthetic Simulation]
    S78 --> Gate{Viability Gate\nQuality + Latency <= SLA + Cost < Value}
    Gate -->|Pass| S9[Step 9: Phased Rollout + Online Quality Flywheel]
    S9 -.->|Real Failures + Sim Fill| S3
```

## Scenarios

```gherkin
Feature: End-to-End 9-Step Evaluation Roadmap and Enterprise Principles

  Scenario: Enforcing ordered progression so uncalibrated autoraters cannot scale prematurely
    Given an EvaluationRoadmapTracker starting at Step 1
    When attempting Step 6 scaled autorater execution without completing Step 3 human gold baseline and Step 5 rubric agreement
    Then RuntimeError blocks premature scaling preventing uncalibrated evaluation drift
    When Steps 1 through 9 complete in valid prerequisite order
    Then roadmap completion reaches 9 of 9 steps cleanly

  Scenario: Tier-1 deterministic filters reject malformed candidates before paying autorater cost
    Given 4 candidate outputs where 2 exceed max_tokens or leak PII patterns caught by regex
    When ThreeTierEvaluatorFunnel runs deterministic pre-filtering before Tier-3 calibrated autorater
    Then only 2 compliant candidates invoke the autorater, saving 2 judge calls

  Scenario: Separating high-level system readiness from targeted internal trajectory diagnostics
    Given a capstone evaluation run containing system pass_rate alongside tool/trajectory breakdown
    When generating system summary vs engineering diagnostics
    Then stakeholders view KPI/ROI pass metrics while engineers see specific failing internal step details

  Scenario: Enforcing enterprise viability (accuracy must pair with SLA latency and positive ROI)
    Given candidate A achieving 0.96 accuracy with 3500ms latency (budget 2000ms)
    And candidate B achieving 0.95 accuracy with 900ms latency and cost $400 vs $2000 business value
    When evaluate_enterprise_viability inspects both candidates
    Then candidate A fails viability while candidate B is approved with positive net ROI

  Scenario: Closing Step 9 phased rollout with synthetic edge cases feeding ongoing baseline
    Given phased online rollout flagging a rare edge case alongside cold-start simulation prompts
    When Step 8 synthetic data and Step 9 flywheel enrich the offline suite
    Then total regression coverage expands cleanly across iterations
```
