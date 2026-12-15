# Spec: User Simulator Runner & Non-Production Tool Safety

## Architecture

```mermaid
sequenceDiagram
    participant Config as SimulatorConfig (max_turns=5, model)
    participant UserSim as User Simulator (Simulated User)
    participant Agent as Registered Agent Version (REAL Execution)
    participant Backend as Non-Prod / Eval-Safe Tool Backend
    participant TraceStore as Session + Per-Turn Traces

    Config->>UserSim: starting_prompt + conversation_plan
    loop Up to max_turns or Resolved
        UserSim->>Agent: Simulated User Message
        Agent->>Backend: REAL Tool Execution (safe non-prod target)
        Backend-->>Agent: Real Tool Result
        Agent-->>UserSim: Agent Response
        Agent->>TraceStore: Append Immutable Turn Trace
    end
```

## Scenarios

```gherkin
Feature: Multi-Turn User Simulator Execution and Tool Side-Effect Protection

  Scenario: User Simulator runs turn loop until conversation resolves and records per-turn traces
    Given a case with a vague starting prompt and a disambiguation conversation plan
    When UserSimulatorRunner runs against the registered agent within max_turns=5
    Then turns execute sequentially until resolved and record inputs, replies, and actual tool calls per turn

  Scenario: Default max_turns limit of 5 prevents infinite multi-turn loops
    Given a stubborn conversation plan and an agent that never triggers resolution
    When running with default SimulatorConfig (max_turns=5)
    Then execution halts cleanly at 5 invocations and records stop_reason='max_turns_reached'

  Scenario: Agent executes real tools during User Simulator runs
    Given an agent configured with a non-production tool backend
    When the simulated user triggers a ticket escalation flow
    Then the backend state reflects the real executed tool call and trace captures exact arguments

  Scenario: Safety pre-check flags production tool endpoints when no Gemini sandbox exists
    Given a registered agent whose tool endpoint still targets 'production'
    When invoking simulate with require_non_prod_tools=True
    Then RuntimeError warns that no built-in sandbox exists to block production side effects

  Scenario: Increasing max_turns above default 5 accommodates deep troubleshooting flows
    Given a 6-turn scripted plan requiring more than 5 turns to resolve
    When configuring SimulatorConfig(max_turns=7)
    Then the session completes all required turns beyond the default 5-turn cap cleanly
```
