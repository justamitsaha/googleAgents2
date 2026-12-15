# Spec: Evaluation-Driven Development Lifecycle

## Architecture

```mermaid
flowchart TB
    S1[1. Organizational Goals & KPIs] --> S2[2. Map KPIs -> Measurable Agent Metrics]
    S2 --> S3[3. Design & Build\nHITL vs Auto + Subagents + Vibe Checks]
    S3 --> S4[4. Evaluate Pre-Launch Gate\nBaseline + 100% Guardrails + Simulation]
    S4 -->|Fail Gate| S5[5. Optimize & Hill Climb\nMeasure Deltas vs Baseline]
    S5 --> S4
    S4 -->|Pass Gate + A/B CSAT| S6[6. Deploy & Monitor\nOnline Correction Telemetry + Sampled Audits]
    S6 -->|Failure-Loop Feed| Golden[(Offline Golden Dataset)] -.-> S4
```

## Scenarios

```gherkin
Feature: Six-Stage Evaluation-Driven Development and Feedback Loops

  Scenario: Translating organizational KPIs into measurable technical capabilities
    Given an e-commerce KPI ("auto_resolve_30pct_in_2h", target CSAT >= 4.5)
    When mapped through build_kpi_capability_plan
    Then measurable capabilities cover return_f1, refund_mae, handoff_precision, and helpfulness_score

  Scenario: Baseline evaluation enforces 100% guardrail pass and metric thresholds at Pre-Launch Gate
    Given configs/prelaunch_plan.json thresholds requiring 100% guardrail pass and handoff_precision >= 0.90
    When baseline evaluation records guardrail pass 1.0 but handoff_precision = 0.72
    Then PreLaunchGate rejects launch and identifies handoff_precision as the failing blocker

  Scenario: Hill-climbing measures positive deltas while rejecting guardrail regressions
    Given baseline_v1 failing handoff_precision and candidate_v2 fixing routing triggers to handoff_precision = 0.93
    When compare_hill_climb runs with zero guardrail regressions
    Then candidate_v2 passes PreLaunchGate with positive handoff delta
    When candidate_v3 raises helpfulness slightly but drops guardrail pass below 1.0
    Then hill climber rejects candidate_v3 due to regression

  Scenario: Production telemetry detects agent correction spikes and feeds failures into golden set
    Given production interaction logs where human reps override 4 out of 10 chatbot determinations
    When ProductionMonitor computes agent_correction_rate against alert threshold 0.15
    Then a drift alert fires and unique failed logs are appended to the offline golden dataset without duplicates

  Scenario: Lifecycle phase selects appropriate evaluator weight (lightweight vs heavy judge)
    Given lifecycle stages ("design", "evaluate", "deploy_monitor")
    When querying recommended evaluator mode
    Then "design" uses fast vibe checks, "evaluate" permits offline full LLM-as-a-judge, and "deploy_monitor" enforces lightweight online telemetry
```
