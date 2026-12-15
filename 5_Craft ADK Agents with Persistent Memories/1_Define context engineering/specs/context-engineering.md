# Context Engineering & Lifecycle Specification

## 1. Background
- **Purpose**: Model dynamic per-turn context engineering across the 3 payload categories (Behavior, Evidence, Immediate Task), token-budget compression to prevent cost bloat and context rot, the 4-stage lifecycle (blocking hot-path assembly + background memory persistence), and the ADK persistence triad (`Session`, `MemoryBank`, `SkillsRegistry`).

## 2. Four-Stage Per-Turn Lifecycle

```mermaid
flowchart LR
    Q["User Prompt"] --> R["1. Retrieve (Memory Bank, RAG, Session, Skills Registry)"]
    R --> A["2. Assemble (Hot Path: 3 Categories + History Compression + Pruning)"]
    A --> E["3. Execute (Iterative LLM + Tool Loop)"]
    E --> RESP["Return Response to User"]
    E -.->|"Background async"| P["4. Consolidate & Persist (Memory Bank + Session)"]
```

## 3. Gherkin Scenarios

```gherkin
Feature: Dynamic Context Engineering and ADK Persistence

  Scenario: Context payload assembles Behavior, Evidence, and Immediate categories
    Given a user query with matching memory, RAG doc, on-demand skill, and session history
    When ContextManager assembles the turn payload
    Then the payload explicitly separates behavioral guidance, substantive evidence, and immediate task fields

  Scenario: History compression prevents context rot and stays within token budget
    Given a conversation session with 8 long turns exceeding history_budget_tokens
    When assembling the context payload
    Then older turns are summarized into a compact recap while keeping recent turns intact
    And total history tokens stay within history_budget_tokens

  Scenario: Irrelevant memories and skills are pruned out of the context window
    Given MemoryBank and SkillsRegistry containing both relevant and unrelated entries
    When querying about "quarterly billing dispute"
    Then only billing-relevant memories and skills enter the payload

  Scenario: Hot-path assembly blocks until ready while memory consolidation runs in background
    Given a turn that discovers a new user preference ("prefer concise CSV tables")
    When ContextManager executes the turn
    Then retrieval and assembly complete before the LLM call
    And memory consolidation executes via background task persistence accessible in future sessions

  Scenario: ADK persistence triad separates Session scratchpad from MemoryBank and Skills
    Given SessionStore (single conversation) and MemoryBank (cross-session)
    When Session 1 ends and a brand-new Session 2 starts for the same user
    Then Session 2 has empty turn history from Session 1 but recalls consolidated MemoryBank facts
```
