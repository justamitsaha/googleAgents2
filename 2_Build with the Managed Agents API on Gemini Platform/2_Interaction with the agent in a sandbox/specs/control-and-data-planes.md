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

## 3. Pinned Versions
| Component / Dependency | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for local simulation and Managed Agents SDK |
| Base Agent Model | `gemini-2.5-pro` | Default `base_agent` used by `cymbal-merch-analyst` |
| API Surface | Managed Agents API (`client.agents` + `client.interactions`) | Control Plane CRUD/LROs + Data Plane execution |

## 4. Technical Design

### Control Plane & Data Plane Contracts (`managed_agents_runtime.py`)
1. **`AgentsControlPlane` (`client.agents`):**
   - `create(id, base_agent, system_instruction, tools, environment, polls_until_done)` returns a `LongRunningOperation` (`done=False` while pending) rather than exposing the agent immediately.
   - `poll_operation(operation_id)` advances the LRO until `done=True` and persists `AgentDefinition`.
   - `get`, `update`, and `delete` manage persisted agent configurations until explicit deletion.
2. **`InteractionsDataPlane` (`client.interactions`):**
   - `create(agent, input, max_steps=8)` loads the stored `AgentDefinition`, provisions an `EphemeralSandbox` initialized from `EnvironmentBounds` (`mounted_files`, `network_allowlist`), and runs the reason-act loop until `"final"` or `max_steps_reached`.
   - Rejects undeclared tools with `PermissionError` and dispatches `"built_in"` tools (with sandbox injection), `"mcp"` tools, and `"local"` Python tools.
3. **Cymbal Reference Wiring (`cymbal_managed_agent.py`):**
   - `create_cymbal_client()` creates `"cymbal-merch-analyst"` via LRO polling with one tool of each kind (`read_mounted_file`, `inventory_mcp`, `classify_decline`) and mounted Q3 sales data.

## 5. Gherkin Scenarios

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
