# ADK Code Execution Workflow Specification

## 1. Background
- **Purpose**: Integrate sandboxed code execution into an ADK `LlmAgent` + async `Runner`, contrast `AgentEngineSandboxCodeExecutor` (stateful, isolated, requires `us-central1`) against `BuiltInCodeExecutor` (stateless, in-process, no region restriction), track dual multi-turn state, and guarantee cleanup via `try/finally` and idle-sandbox sweeping.

## 2. Multi-Turn Trust Boundary & Cleanup Flow

```mermaid
sequenceDiagram
    participant User
    participant Runner as ADK Runner (Session + Artifact + Memory)
    participant Agent as LlmAgent (financial_analyst)
    participant Exec as AgentEngineSandboxCodeExecutor (us-central1)

    User->>Runner: run_async(user_id, session_id, new_message)
    Runner->>Agent: Invoke turn with session dialogue
    Agent->>Exec: Generated Python code
    Exec-->>Agent: Parsed stdout / file chunks (state kept in sandbox)
    Agent-->>Runner: Final response (event.is_final_response() == True)
    Runner-->>User: Synthesized answer
    Note over Runner,Exec: try/finally guarantees sandbox deletion even on exception
```

## 3. Gherkin Scenarios

```gherkin
Feature: Integrating Code Execution into ADK Agent Workflows

  Scenario: AgentEngineSandboxCodeExecutor enforces us-central1 region requirement
    Given a sandbox_resource_name in "europe-west1"
    When configuring AgentEngineSandboxCodeExecutor
    Then it raises a ValueError noting us-central1 is required
    And a sandbox_resource_name in "us-central1" succeeds

  Scenario: AgentEngineSandboxCodeExecutor persists state across turns while BuiltInCodeExecutor does not
    Given a Runner executing Turn 1 (load portfolio list) and Turn 2 (compute mean from Turn 1)
    When using AgentEngineSandboxCodeExecutor
    Then Turn 2 succeeds using Turn 1's in-memory variable
    And when using BuiltInCodeExecutor, Turn 2 fails with NameError because state is not persisted

  Scenario: Runner.run_async emits intermediate events and final is_final_response event
    Given an async session created in InMemorySessionService
    When iterating async for event in runner.run_async(...)
    Then intermediate code-generation/execution events precede the final event
    And event.is_final_response() is True only on the synthesized answer event

  Scenario: try/finally cleanup deletes the sandbox even when a turn raises an exception
    Given an active sandbox managed in a try/finally session block
    When an exception occurs during Turn 2
    Then finally executes sandboxes.delete and removes the active sandbox

  Scenario: Periodic idle-sandbox sweep deletes sandboxes past idle timeout
    Given two sandboxes where one has been idle longer than idle_timeout
    When the periodic sweeper runs
    Then only the idle sandbox is deleted and the active sandbox remains
```
