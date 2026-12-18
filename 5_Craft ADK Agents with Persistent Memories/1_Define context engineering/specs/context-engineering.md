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

## 3. Pinned Versions
| Component / Contract | Value / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for context payload, compression, and persistence simulation |
| Token Estimator | `~4 chars/token` (`estimate_tokens`) | Deterministic offline budget guard for `history_budget_tokens` |
| ADK Persistence Triad | `SessionStore`, `MemoryBank`, `SkillsRegistry` | Maps 1-to-1 to Sessions, Memory Bank, and Skills Registry on Gemini platform |

## 4. Technical Design

### Context Anatomy & Persistence Contracts (`context_engine.py`)
1. **Three Context Categories (`ContextPayload`):**
   - `BehaviorContext`: `system_instruction`, `tool_schemas`, `few_shot_examples`.
   - `EvidenceContext`: `long_term_memories`, `rag_documents`, `loaded_skills`, `tool_outputs`, `sub_agent_outputs`, `artifacts`.
   - `ImmediateContext`: `history_summary`, `recent_turns`, `scratchpad`, `user_prompt`.
2. **Anti-Rot Compression (`compress_history`):**
   - When turn tokens exceed `history_budget_tokens` and `len(turns) > keep_recent_turns`, summarizes older turns into `"Earlier summary: ..."` and retains recent turns within budget (`was_compressed=True`).
3. **ADK Persistence Triad (`SessionStore`, `MemoryBank`, `SkillsRegistry`):**
   - `SessionStore`: scoped per `session_id` (turns + scratchpad).
   - `MemoryBank`: consolidates user facts across sessions (`consolidate`) and retrieves only query-matching memories (`retrieve`).
   - `SkillsRegistry`: loads only keyword-relevant domain skills (`load_relevant`).
4. **4-Stage Lifecycle (`ContextManager.run_turn`):**
   - Blocking hot path (`retrieve` → `assemble`), followed by `llm_fn(payload)`, then session append + background memory consolidation (`background_jobs`).

## 5. Gherkin Scenarios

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
