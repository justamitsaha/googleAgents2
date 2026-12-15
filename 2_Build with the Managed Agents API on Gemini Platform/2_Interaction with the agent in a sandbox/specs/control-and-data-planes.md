# Control Plane & Data Plane Architecture Specification

## 1. Background
- **Purpose**: Separate persistent agent definition (`Agents API` control plane) from ephemeral runtime execution (`Interactions API` data plane), illustrating the 4-layer capability stack and Long-Running Operation (LRO) pattern.
- **Boundary**: The developer supplies intent (instructions, allowed tools, environment bounds); the platform runs the sandbox, skill mounts, 3-kind tool dispatch, and reason-act orchestrator.

## 2. Architecture Flow

```mermaid
sequenceDiagram
    participant Dev as Developer / Caller
    participant CP as Control Plane (Agents API)
    participant DP as Data Plane (Interactions API)
    participant Orch as Platform Orchestrator & Sandbox

    Dev->>CP: client.agents.create(id="cymbal-merch-analyst", ...)
    CP-->>Dev: LRO handle (done=False)
    Dev->>CP: poll operation until done=True
    CP-->>Dev: Persisted AgentDefinition

    Dev->>DP: client.interactions.create(agent="cymbal-merch-analyst", input="...")
    DP->>CP: Load stored AgentDefinition
    DP->>Orch: Provision sandbox + mount skills + bind tools (built-in, MCP, local)
    Orch->>Orch: Reason-Act loop until final answer
    Orch-->>Dev: Ephemeral InteractionResponse
```

## 3. Gherkin Scenarios

```gherkin
Feature: Managed Agents Control Plane & Data Plane

  Scenario: Creating an agent returns an LRO that resolves on polling
    Given an Agents API control plane
    When client.agents.create is called for "cymbal-merch-analyst"
    Then it returns a Long-Running Operation with done = false
    And polling the operation transitions done = true and persists the agent

  Scenario: Define once on control plane, run many times on data plane
    Given "cymbal-merch-analyst" is persisted on the control plane
    When client.interactions.create is invoked twice with different inputs
    Then both interactions reuse the same stored agent configuration
    And each interaction produces an independent ephemeral response

  Scenario: Platform orchestrator dispatches built-in, MCP, and local tools
    Given an agent configured with built-in, MCP, and local function tools
    When the data plane runs the reason-act loop
    Then the orchestrator dispatches each tool kind according to its binding and halts cleanly

  Scenario: Deleting an agent removes it from the control plane
    Given "cymbal-merch-analyst" exists on the control plane
    When client.agents.delete("cymbal-merch-analyst") is called
    Then subsequent client.interactions.create calls fail with a not-found error
```
