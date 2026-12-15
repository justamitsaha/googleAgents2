# Spec: Gemini Platform Data Persistence & Agent Runtime

## Architecture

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

## Scenarios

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
