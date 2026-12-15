# Spec: Predefined Metric Registry & Scope Matching

## Architecture

```mermaid
flowchart TB
    Rubrics[Pass/Fail Rubrics\nUnit Behavioral Assertions] --> Agg[Metric Score Aggregator]
    Agg --> Reg[Metric Registry - Metrics Tab\n7 Predefined Google Metrics + Custom]
    Reg -->|Default Pre-Selection| Defaults[4 Single-Turn Defaults\nResponse Quality, Hallucination, Tool Use, Safety]
    Reg -->|Optional Multi-Turn Add-On| Multi[3 Multi-Turn Predefined Metrics\nTask Success, Multi-Turn Tool Use, Trajectory]
    Defaults --> Sel[Experiment / Monitor Metric Selector]
    Multi --> Sel
    Sel --> Grade[Grade Recorded Session\nExpose Compounding Cross-Turn Failures]
```

## Scenarios

```gherkin
Feature: Metric Registry, Predefined Scopes, and Experiment Defaults

  Scenario: Metrics aggregate individual pass/fail rubrics into normalized scores
    Given a MetricDefinition composed of 2 pass/fail rubrics
    When a session satisfies 1 rubric and fails 1 rubric
    Then the aggregated Metric score equals 0.50 with per-rubric details

  Scenario: Metric Registry preloads all 7 Google-managed predefined metrics and 4 experiment defaults
    Given a fresh MetricRegistry initialized with Google predefined metrics
    When listing all registered metrics and requesting New Experiment defaults
    Then 7 predefined metrics exist across single-turn and multi-turn scopes and 4 single-turn defaults pre-populate

  Scenario: Single-turn metrics miss compounding multi-turn failures caught by multi-turn metrics
    Given a 3-turn session where each isolated turn is polite, grounded, and invokes a syntactically valid tool
    But the conversation repeats redundant lookups and never resolves the user's goal
    When evaluating with the 4 single-turn defaults vs adding Agent Multi-Turn Task Success and Trajectory Quality
    Then single-turn defaults report 1.0 across turns while multi-turn metrics flag the failure

  Scenario: Evaluation setup supports adding multi-turn metrics and removing unwanted defaults
    Given an ExperimentMetricSelector initialized with the 4 New Experiment defaults
    When removing 'Safety' and adding 'Agent Multi-Turn Task Success'
    Then the resulting active metric set reflects exact user customization

  Scenario: Registered metrics execute consistently across offline experiments and online monitors
    Given a metric retrieved from MetricRegistry
    When evaluating an offline batch vs an online monitor sample containing the same session
    Then both runs invoke the exact same MetricDefinition and produce identical scores
```
