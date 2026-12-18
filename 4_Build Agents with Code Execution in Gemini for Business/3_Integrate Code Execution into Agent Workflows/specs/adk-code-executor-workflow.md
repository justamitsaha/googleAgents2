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

## 3. Pinned Versions
| Component / Contract | Value / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Async `Runner.run_async` + `IsolatedAsyncioTestCase` |
| `REQUIRED_SANDBOX_REGION` | `us-central1` | Enforced by `AgentEngineSandboxCodeExecutor` |
| ADK Services | `InMemorySessionService`, `InMemoryArtifactService`, `InMemoryMemoryService` | Swap `InMemoryMemoryService` for Agent Memory Bank in prod |

## 4. Technical Design

### Executors, Async Runner & Cleanup (`adk_code_workflow.py`)
1. **`AgentEngineSandboxCodeExecutor` vs. `BuiltInCodeExecutor`:**
   - `AgentEngineSandboxCodeExecutor` validates `sandbox_resource_name` matches `us-central1` (raising `ValueError` otherwise), isolates execution, and persists Python variables in `SandboxRecord.namespace` across turns while updating `last_active_at`.
   - `BuiltInCodeExecutor` runs in-process with a fresh ephemeral namespace per call (stateless).
2. **`Runner.run_async(...)`:**
   - Wires `LlmAgent`, `session_service`, `artifact_service`, and `memory_service`.
   - Yields `RunnerEvent("code_generated")`, `RunnerEvent("code_result")`, and `RunnerEvent("final_response")` (where `is_final_response() == True`).
3. **Cleanup & Cost Control (`SandboxBackendRegistry` & `financial_analyst_demo.py`):**
   - `run_financial_analyst_session()` wraps multi-turn `run_async` loops in `try/finally` calling `registry.delete(sandbox_name)` even if a turn raises.
   - `SandboxBackendRegistry.sweep_idle(now, idle_timeout)` deletes sandboxes idle past `idle_timeout`.

## 5. Gherkin Scenarios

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
