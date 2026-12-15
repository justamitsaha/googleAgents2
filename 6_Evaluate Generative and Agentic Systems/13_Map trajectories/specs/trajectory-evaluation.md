# Spec: ReAct Trajectory Evaluation & Root-Cause Ranking

## Architecture

```mermaid
flowchart TB
    Log[Agent Trajectory Log\nThought -> Action -> Observation -> Final Answer] --> Eval
    Golden[(Golden Trajectory\nExpected Tool Calls & Args)] --> C1

    subgraph Eval[Trajectory Evaluation Engine]
        C1[1. Golden Alignment\nExact / In-Order / Tool P & R]
        C2[2. General Characteristics\nStep Count / Error Rate / Loops]
        C3[3. Failure Categorization\nTool Misuse / Reasoning / Loop]
    end
    C1 & C2 --> Fragile{Final OK + Internal Faults?}
    Fragile -->|Yes| Flag[Flag Fragile Recovery\nCost & Latency Risk]
    C3 --> Prio[Ranked Hill-Climb Priorities]
```

## Scenarios

```gherkin
Feature: ReAct Trajectory Mapping, Alignment Scoring, Fragile Recovery Detection, and Root-Cause Triage

  Scenario: Evaluating the 7-step sales analysis golden trajectory cleanly
    Given the 7-step sales trajectory calling calculate_date_offset(days=1) then historical_sales(item_id="A17", date="2026-01-26")
    When compared against the golden trajectory
    Then exact_action_match is True, tool precision and recall equal 1.0, internal_error_rate is 0.0, and fragile_recovery is False

  Scenario: Detecting fragile recovery when final answer succeeds despite internal errors and retries
    Given a trajectory that passes wrong args first, hits an error, retries, and still returns "4882 units"
    When evaluate_trajectory runs
    Then final_answer_correct is True while exact_action_match is False, internal_error_rate > 0, and fragile_recovery is True

  Scenario: Comparing exact sequence match vs in-order subsequence match and parameter accuracy
    Given an extra harmless lookup inserted between two valid golden actions with exact arguments
    When evaluate_trajectory compares strict exact match vs in-order subsequence coverage
    Then exact_action_match is False while in_order_golden_coverage equals 1.0 and tool_recall equals 1.0 with precision < 1.0

  Scenario: Measuring general trajectory characteristics including loop stagnation
    Given a trace invoking calculate_date_offset(days=1) three identical consecutive times
    When evaluating general trajectory characteristics
    Then loop_stagnation_detected is True and step_efficiency drops below 1.0

  Scenario: Categorizing trajectory failures to prioritize hill-climbing fixes
    Given a batch of traces exhibiting repeated tool_misuse, loop_stagnation, and reasoning_error failures
    When prioritize_hill_climb_fixes aggregates failure counts across the batch
    Then root causes are ranked descending by frequency for targeted hill climbing
```
