# Spec: Collaborative Memory Stack & ADK `MemoryService` Backends

## 1. Background ("Why")

Session logs preserve every conversational turn verbatim, which causes prompt bloat, rising token latency, and forgotten user context as soon as a session closes or overflows. Conversely, static RAG databases know company policies but remain blind to individual users.

ADK defines persistent **Memory** to bridge this gap with three architectural guardrails:
- **Active consolidation over raw hoarding:** A memory manager (`VertexAiMemoryBankService`) extracts and updates single canonical facts (`pref:airplane_seat`) plus procedural strategies (`procedural:<tool>`) instead of duplicating contradictory chat turns.
- **Framework-agnostic serialization:** Returning plain `dict` / `str` payloads (`MemoryHit.to_framework_agnostic_dict()`) lets multiple runtimes (ADK, LangGraph) share one user memory store without vendor lock-in.
- **User expertise (`Memory`) + Fact expertise (`RAG`):** Keeping dynamic user memories separate from static `ExternalKnowledgeBase` policies enables deterministic prompt assembly while ensuring cross-user analytics strip all `user_id` identifiers.

## 2. Visual Architecture

```mermaid
flowchart LR
    U([1. User / Auth Identity]) --> Dev[2-3. Developer Logic\nStart hooks & Memory-as-a-Tool]
    Dev --> Fwk[4. Agent Framework\nADK / LangGraph Context Stuffer]
    Fwk <--> Sess[(5. Session Storage\nRaw Dialogue Turns)]
    Fwk <--> MM[6. Active Memory Manager\nExtract + Consolidate + Compact]
    Sess -->|ingest history| MM
    Fwk <--> KB[(7. External Knowledge DB\nStatic FAQs / Docs — RAG)]

    subgraph Backends[Three ADK MemoryService Providers]
        B1[InMemoryMemoryService\nKeyword over raw turns]
        B2[VertexAiMemoryBankService\nConsolidated facts + semantic search]
        B3[VertexAiRagMemoryService\nKnowledge Engine vector search]
    end
    MM -.-> Backends
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `math`, `re`, `collections.Counter`, `dataclasses`, `json`, `unittest`)
- **ADK Memory Interface:** `MemoryService` (`add_session_to_memory`, `search_memory`) modeling `InMemoryMemoryService`, `VertexAiMemoryBankService`, and `VertexAiRagMemoryService`
- **Portable Record Contract:** `{"content": str, "kind": str, "topic": str, "score": float}` (`MemoryHit.to_framework_agnostic_dict()`)

## 4. Technical Design

| Component | Responsibility | Behavioral Contract |
| :--- | :--- | :--- |
| `MemoryService` (ABC) | Unified ingestion & retrieval API | `add_session_to_memory(session) -> int`, `search_memory(app_name, user_id, query, top_k=5)` |
| `InMemoryMemoryService` | Prototyping RAM store | Stores raw `"author: content"` lines (`kind="raw_turn"`); literal token overlap search |
| `VertexAiMemoryBankService` | Active fact & procedural manager | Consolidates keyed facts (`user_fact`) and succeeded tools (`procedural_playbook`); semantic search; `raw_vs_compacted_footprint()`; `aggregate_anonymized_insights()` |
| `VertexAiRagMemoryService` | Transcript corpus index | Requires non-empty `project_id` & `knowledge_corpus_id` (else `ValueError`); cosine vector search over `rag_transcript` |
| `ExternalKnowledgeBase` | Static business domain RAG (Layer 7) | `retrieve_facts(query, top_k=2)` returns matching FAQ strings |
| `LangGraphAdapter` | Cross-framework consumer | Reads plain portable dicts from any `MemoryService` |
| `build_agent_turn_context()` | Dual-context assembler | Combines `user_memories` + `rag_facts` for an agent turn |

**Core Invariants:**
1. Updating an existing preference key (e.g., `window` -> `aisle` under `pref:airplane_seat`) replaces the consolidated record rather than accumulating duplicates.
2. `aggregate_anonymized_insights(app_name)` aggregates counts purely by `topic`, never returning any `user_id`.
3. `VertexAiRagMemoryService` raises `ValueError` if `project_id` or `knowledge_corpus_id` is empty.

## 5. Gherkin Scenarios

```gherkin
Feature: Collaborative Memory Stack and ADK MemoryService Backends

  Scenario: Comparing InMemory, VertexAiMemoryBank, and VertexAiRag retrieval behavior
    Given identical multi-turn Session history stating a window seat preference and flight query
    When ingested into InMemoryMemoryService, VertexAiMemoryBankService, and VertexAiRagMemoryService
    Then InMemoryMemoryService matches literal keywords over full turns
    And VertexAiMemoryBankService consolidates extracted facts and matches semantically without literal overlap
    And VertexAiRagMemoryService retrieves raw indexed chunks from its Knowledge Engine corpus

  Scenario: Combining dynamic user Memory with static external RAG knowledge
    Given VertexAiMemoryBankService stores a user seat preference and ExternalKnowledgeBase holds airline baggage FAQ rules
    When the agent answers a flight baggage and seating question
    Then prompt context includes both retrieved user memory and matched RAG facts

  Scenario: Compacting session size and learning procedural tool strategies
    Given a verbose multi-turn session with repeated filler plus a successful tool execution trace
    When Memory Bank ingests the session and extracts procedural memory
    Then compacted memory character/token footprint is smaller than the raw session transcript
    And procedural memory records the successful tool strategy for future turns

  Scenario: Cross-framework interoperability via framework-agnostic records
    Given an ADK agent persists user memories via MemoryManager using plain dict/str records
    When a separate LangGraphAdapter queries the same MemoryManager for that user_id
    Then LangGraphAdapter receives identical dictionary memories without framework coupling

  Scenario: Privacy-preserving trend aggregation across multiple users
    Given VertexAiMemoryBankService holds topic memories across multiple user IDs
    When aggregate_anonymized_insights inspects memory categories across users
    Then recurring topic counts are returned with zero user_id fields exposed
```
