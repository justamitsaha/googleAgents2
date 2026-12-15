# Spec: Autonomous Memory Generation Pipeline & Triggers

## Architecture

```mermaid
flowchart TB
    Call[GenerateMemories\nimmediate or wait_for_completion=False] --> Router{Source Type}
    Stream[IngestEvents Stream\nevent_id dedup + 24h failsafe] --> Rules{Trigger Rule\nevent_count / idle_duration\nfixed_interval / force_flush}
    Rules -->|triggered| Router

    Router -->|direct_contents_source| ETL2[2. LLM Extraction & Topic Filter]
    Router -->|direct_memories_source| ETL3[3. Consolidation / Self-Edit\n+ Metadata MERGE]
    ETL2 -->|topic match| ETL3
    ETL2 -->|no match| Skip[Drop Noise]
    ETL3 --> ETL4[(4. Durable Store)]
    ADK[ADK CallbackContext & Tools\nadd_session_to_memory / search_memory] <--> ETL4
```

## Scenarios

```gherkin
Feature: Memory Generation ETL, Background Execution, Stream Triggers, and ADK Tools

  Scenario: Running 4-stage ETL and comparing direct_contents_source vs direct_memories_source
    Given a Memory Bank tracking preferences and project notes
    When GenerateMemories runs with direct_contents_source containing one relevant utterance and one chitchat turn
    Then off-topic chitchat is filtered out while the matched preference is consolidated
    When GenerateMemories runs with direct_memories_source and metadata_merge_strategy "MERGE"
    Then extraction LLM is skipped, the explicit fact goes straight to consolidation, and typed metadata keys merge cumulatively

  Scenario: Asynchronous wait_for_completion=False defers pipeline cost off the request path
    Given GenerateMemories is called with config {"wait_for_completion": False}
    Then it returns a pending BackgroundOperation immediately without blocking
    When background workers flush pending operations
    Then the consolidated memory becomes searchable

  Scenario: IngestEvents validates interval multiples of 60 and handles triggers plus 24h auto-flush
    Given a stream with idle_duration or fixed_interval NOT divisible by 60
    Then ingest_events raises ValueError
    When valid event_count=3, force_flush, or 24-hour safety timeout thresholds are met with duplicate event_ids
    Then duplicate event_ids are ignored once and the exact unique buffer flushes automatically

  Scenario: ADK CallbackContext add_session_to_memory and ToolContext search_memory integration
    Given an ADK Runner session containing user preferences
    When end-of-session CallbackContext invokes add_session_to_memory
    Then a subsequent session retrieves those memories via ToolContext.search_memory scoped to (app_name, user_id)

  Scenario: CadenceController avoids reprocessing already-consolidated events across turns
    Given a multi-turn conversation running under cadence=2
    Then generation only triggers on turns 2 and 4 and processes only the delta turns since the prior checkpoint
```
