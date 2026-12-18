# Spec: Gemini Platform Data Persistence & Agent Runtime

## 1. Background
- **Purpose**: Model managed persistence on the Gemini platform—combining **Agent Platform Sessions** (`SessionEvents` scoped by required `user_id`), **Memory Bank** (automated `GenerateMemories` extraction + explicit `CreateMemory` tool + `RetrieveMemories` simple/similarity recall), **Skill Registry** (intent-based discovery), and **Agent Runtime** (custom container build scripts, integrated compute/storage, and full deploy/query/delete lifecycle).
- **Why managed persistence**: Keeps conversation history, cross-session user memory, and skill packages durable across restarts while letting ADK wire the 6-step loop automatically (and allowing direct API calls for non-ADK clients).

## 2. Visual Architecture

```mermaid
flowchart LR
    User([User / Client App]) -->|API Request| Runtime[Agent Runtime\nCustom Container + Compute/Storage]
    subgraph ADK[Deployed ADK Agent]
        PromptBuilder[Prompt Assembler]
        ToolExec[Tool & Skill Executor]
    end
    Runtime --> ADK
    PromptBuilder -->|1. RetrieveMemories\nall or similarity| MB[(Memory Bank\nLLM Extraction + Managed Store)]
    ADK -->|2. CreateSession with user_id| Sess[(Agent Platform Sessions\nSessionEvents)]
    PromptBuilder -->|3. ListEvents| Sess
    ADK -->|4. AppendEvent| Sess
    Sess -->|5. GenerateMemories\ninterval / end-of-turn| MB
    ToolExec -->|6. CreateMemory\nmemory-as-a-tool| MB
    ToolExec -->|Discover / Load Skill| SR[(Skill Registry\nInstructions + Code + Docs)]
```

## 3. Pinned Versions
| Component / Dependency | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for offline persistence simulation |
| `google-cloud-aiplatform` | `>=1.80.0` | Installed in `configs/runtime_deployment.json` container spec |
| Base Container Image | `us-docker.pkg.dev/vertex-ai/prediction/adk-python:1.0` | Custom container base image for Agent Runtime |

## 4. Technical Design

### Persistence & Runtime Contracts (`platform_persistence.py`)
1. **`SessionsService`:** Enforces non-empty `user_id` on `create_session()` (raising `ValueError` otherwise), appends chronological `SessionEvent`s (`user`, `tool`, `agent`), and returns ordered history via `list_events()`.
2. **`MemoryBankService`:**
   - `create_memory()` writes or increments `revision` without duplicating identical facts (`category="explicit_tool"` or `"generated_from_session"`).
   - `retrieve_memories(user_id, query, mode)` supports `"all"` (simple retrieval) and `"similarity"` (ranked relevance).
   - `generate_memories(sessions, session_id)` extracts durable user preferences from `SessionEvents`.
3. **`SkillRegistryService`:** Registers `SkillPackage`s and matches them to user intent (`discover_skills`).
4. **`AgentRuntimeService`:** Deploys `ADKAgentApp` with `ContainerSpec` + `ResourceAllocation` (`deploy_agent`), runs the full 6-step persistence loop (`query_agent`), and supports `list_agents`, `get_agent`, and `delete_agent`.

## 5. Gherkin Scenarios

```gherkin
Feature: Gemini Platform Data Persistence & Agent Runtime

  Scenario: Scoping and persisting conversation history in Sessions
    Given a user "user-42" interacts with an agent via Sessions
    When CreateSession is called without a user_id
    Then session creation fails with a ValueError requiring user_id
    When CreateSession is called for "user-42" and user/agent/tool events are appended via AppendEvent
    Then ListEvents returns all SessionEvents in chronological order scoped to that session

  Scenario: Retrieving memories via simple retrieval or similarity search
    Given Memory Bank holds multiple saved memories for "user-42"
    When RetrieveMemories is called with mode="all"
    Then all stored memories for "user-42" are returned
    When RetrieveMemories is called with mode="similarity" and a specific query
    Then only matching memories ranked by relevance are returned

  Scenario: Automated GenerateMemories vs explicit CreateMemory
    Given a session for "user-42" contains persisted SessionEvents with user preferences and project facts
    When GenerateMemories runs at end of turn
    Then durable facts are extracted into Memory Bank without duplicating existing identical facts
    When the agent invokes CreateMemory directly as a tool
    Then the explicit fact is immediately stored in Memory Bank under category "explicit_tool"

  Scenario: Cross-session continuity via ADK automatic runtime handling vs direct API
    Given an ADK agent is deployed to Agent Runtime with Sessions, Memory Bank, and Skill Registry enabled
    When "user-42" completes Session 1 stating a billing currency preference and triggers end-of-turn memory generation
    And "user-42" starts Session 2 with a new session ID and queries the agent
    Then ADK automatically creates each session, retrieves Session 1 memories via RetrieveMemories, and personalizes the Session 2 response
    And a non-ADK client can still invoke Sessions directly via API calls

  Scenario: Agent Runtime deployment, querying, and cleanup lifecycle
    Given a runtime configuration with a custom container build script and resource allocation
    When the developer deploys an ADK agent to Agent Runtime
    Then the deployed agent exposes ACTIVE status, custom container metadata, and integrated storage/compute allocations
    When the developer queries the deployed agent and subsequently calls delete_agent
    Then the query succeeds and delete_agent removes the deployment so further queries fail
```
