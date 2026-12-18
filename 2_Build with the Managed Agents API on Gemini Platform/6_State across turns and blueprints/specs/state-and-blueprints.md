# State Across Turns & Blueprints Specification

## 1. Background
- **Purpose**: Model the three nested state scopes (`Environment` → `Interaction` → `Iteration`), explicit multi-turn continuity via `previous_interaction_id` and `environment=env_id`, and blueprint derivation from a single codebase by varying only `sources` and `tools`.

## 2. Nested State Scopes & Blueprint Flow

```mermaid
flowchart TB
    subgraph ENV["Environment Scope (Persists across runs via env_id)"]
        subgraph INT1["Interaction 1 (run_1)"]
            IT1["Iteration 1: transient context resets per step"] --> IT2["Iteration 2: reads/writes sandbox files"]
        end
        subgraph INT2["Interaction 2 (previous_interaction_id=run_1, environment=env_id)"]
            IT3["Retains Turn 1 dialogue + Turn 1 sandbox files (0 extra provisioning)"]
        end
    end
```

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime (`dataclasses`, `Literal`) for state and blueprint simulation |
| `base_agent` | `antigravity-preview-05-2026` | Shared foundation model across all 5 blueprint variants |
| Continuity Handles | `previous_interaction_id` + `environment` | Independent handles for conversation history vs. sandbox workspace |

## 4. Technical Design

### Nested State Scopes (`state_and_blueprints.py`)
1. **`EnvironmentWorkspace` (Outer Scope):** Keyed by `env_id`; persists files across multiple interactions whenever `environment=env_id` is passed. Omitting `environment` allocates a new empty sandbox and increments `provision_count`.
2. **`StatefulDataPlane.create(...)` (Middle Interaction Scope):** Loads prior conversation history when `previous_interaction_id` is provided, runs up to `max_iterations`, and returns `InteractionOutput(id, environment, dialogue_history, answer, iteration_traces)`.
3. **`IterationState` (Inner Scope):** Instantiated fresh on every reason-act loop step so `transient_scratch` resets per iteration while `EnvironmentWorkspace` files persist.

### Blueprint Composition (`AgentBlueprintFactory`)
- Holds `base_agent`, `description`, and `system_instruction` constant while varying only `sources` and `tools` across five variants: `"data_grounded"`, `"single_skill"`, `"mcp_integrated"`, `"skill_library"`, and `"composite"`.

## 5. Gherkin Scenarios

```gherkin
Feature: Multi-Turn State & Reusable Agent Blueprints

  Scenario: Reusing both previous_interaction_id and environment preserves dialogue and files
    Given Turn 1 saves "top5_declines.json" in the sandbox and returns run_1 and env_1
    When Turn 2 runs with previous_interaction_id=run_1 and environment=env_1
    Then Turn 2 sees Turn 1's dialogue history and "top5_declines.json"
    And no second sandbox is provisioned

  Scenario: Omitting environment on Turn 2 discards Turn 1 files and provisions a new sandbox
    Given Turn 1 saves "top5_declines.json" in env_1
    When Turn 2 runs with previous_interaction_id=run_1 and environment=None
    Then Turn 2 sees Turn 1's dialogue history
    But "top5_declines.json" is missing in the new empty sandbox and provision_count increases

  Scenario: Iteration transient state resets per loop step while sandbox files persist
    Given a multi-iteration interaction run
    When Iteration 1 sets transient scratch and writes "intermediate.txt"
    Then Iteration 2 starts with empty transient scratch
    And Iteration 2 can read "intermediate.txt" from the interaction filesystem

  Scenario: One base agent derives data, skill, MCP, library, and composite blueprints
    Given a fixed base_agent, description, and system_instruction
    When generating blueprints for data_grounded, single_skill, mcp_integrated, skill_library, and composite
    Then all five share the same core fields
    And composite contains longer sources and tools lists with no special composite flag
```
