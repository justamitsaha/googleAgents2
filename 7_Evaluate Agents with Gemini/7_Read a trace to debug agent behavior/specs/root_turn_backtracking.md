# Spec: Trace Ground Truth & Root-Turn Backtracking

## Architecture

```mermaid
flowchart RL
    T3[Turn 3: Symptom\n'VM looks healthy, try restarting it'] -->|Walk Backward| T2[Turn 2: Propagation\nget_logs service='compute']
    T2 -->|Walk Backward| T1[Turn 1: Root Turn\nlookup_resource type='compute'\nUnconfirmed Assumption]
    T1 --> Fix[Actionable Fix\nAsk clarifying question before calling lookup_resource]

    Judge[Metric Score / Rationale] --> Audit{Audit Against Trace Ground Truth}
    T1 --> Audit
    Audit -->|Trace Wrong + Low Score| Bug[Real Behavior Failure]
    Audit -->|Trace Right + Low Score| Noisy[Noisy Judge False Negative]
```

## Scenarios

```gherkin
Feature: Trace Ground Truth Inspection and Backward Root-Turn Debugging

  Scenario: Backtracking from symptom turn isolates Turn 1 as the wrong-product root cause
    Given a 3-turn Cloud SQL incident where the agent assumes Compute Engine in Turn 1, pulls Compute logs in Turn 2, and gives VM advice in Turn 3
    When running backtrack_to_root_turn for actual_entity cloud_sql
    Then Turn 3 is marked as the symptom_turn, Turn 2 as propagated, and Turn 1 as the root_turn with a clarification fix

  Scenario: Auditing judge scores against trace ground truth separates noisy judges from real bugs
    Given two traces where session A exhibits the Compute Engine wrong-product bug and session B asks first and queries cloud_sql
    When a noisy judge scores both sessions at 0.20 (failing)
    Then trace audit classifies session A as REAL_BEHAVIOR_FAILURE and session B as NOISY_JUDGE_FALSE_NEGATIVE

  Scenario: Adding clarification instruction resolves the root turn and fixes downstream turns
    Given a ClarifyingSupportAgent toggled from clarify_ambiguous_product=False to True
    When handling an ambiguous 'my instance is down' incident followed by 'Cloud SQL'
    Then the fixed agent asks first in Turn 1 and invokes lookup_resource(type='cloud_sql') cleanly

  Scenario: Trace inspection handles healthy sessions without inventing false root causes
    Given a session where every tool call matches actual_entity cloud_sql
    When running backtrack_to_root_turn
    Then root_turn is None confirming no path failure occurred in the trace

  Scenario: Turn-by-turn replay exposes exact tool arguments across the session
    Given a multi-turn SessionTraceLog
    When replaying recorded turns in order
    Then every turn preserves prompt text, ordered RecordedToolCall arguments, and response strings
```
