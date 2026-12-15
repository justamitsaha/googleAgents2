# Spec: Collaborative Memory Stack & ADK `MemoryService` Backends

## Architecture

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

## Scenarios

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
