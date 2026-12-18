# Spec: Autonomous Memory Generation Pipeline & Triggers

## 1. Background ("Why")

Generating long-term memories synchronously on every turn stalls user responses with extra LLM latency and burns tokens re-extracting chitchat or already-processed turns. Yet waiting endlessly risks dropping insights when users abandon sessions.

Memory Bank resolves these tensions through deterministic pipeline boundaries:
- **Four-stage ETL with explicit bypass (`direct_memories_source`):** Raw turns (`direct_contents_source`) go through extraction and topic filtering before consolidation, whereas agent-extracted facts (`direct_memories_source`) skip the extraction LLM and jump directly to conflict resolution and `metadata_merge_strategy="MERGE"`.
- **Non-blocking execution (`wait_for_completion=False`):** Decouples memory writes from the user-facing response path via asynchronous `BackgroundOperation` handles.
- **Deterministic stream & timer contracts (`IngestEvents`):** Enforces `event_id` deduplication, strict positive multiples of `60` seconds for `idle_duration` / `fixed_interval`, and a `24 * 60 * 60`s (`TWENTY_FOUR_HOURS_SEC`) failsafe flush for abandoned streams.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `asyncio`, `dataclasses`, `re`, `time`, `uuid`, `json`, `unittest`)
- **ADK Integration Reference:** `VertexAiMemoryBankService`, `CallbackContext.add_session_to_memory()`, `ToolContext.search_memory()`, `LoadMemoryTool` / `PreloadMemoryTool`
- **Timer Constants:** `TWENTY_FOUR_HOURS_SEC = 86400`; `idle_duration` and `fixed_interval` must satisfy `val > 0 and val % 60 == 0`

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `MemoryGenerationBank` | Core ETL + stream trigger engine | Implements `generate()`, `flush_background_operations()`, `ingest_events()`, `check_stream_timers()`, `retrieve()` |
| `BackgroundOperation` | Deferred job handle | Returned immediately when `wait_for_completion=False`; becomes `done=True` after background flush |
| `ConsolidatedMemory` & `PipelineStats` | Output record & telemetry | Tracks `fact`, `topic`, merged `metadata`, `extraction_llm_calls`, `consolidation_llm_calls`, `events_processed`, `deduplicated_skips` |
| `VertexAiMemoryBankService`, `CallbackContext`, `ToolContext` | ADK lifecycle & retrieval hooks | `add_session_to_memory()` ingests session events under `(user_id, app_name)`; `search_memory()` queries scoped consolidated facts |
| `CadenceController` | Delta turn checkpointing | Triggers `generate()` only when `turn_number % cadence_turns == 0`, advancing `_cursor` to prevent reprocessing |

**Pipeline Invariants:**
1. Calling `generate()` with `direct_memories_source` does not increment `stats.extraction_llm_calls`.
2. `_validate_trigger_rule()` raises `ValueError` if `idle_duration` or `fixed_interval` is `<= 0` or not divisible by `60`.
3. `metadata_merge_strategy="MERGE"` preserves prior typed metadata keys on an existing candidate while adding incoming keys.
4. `CadenceController.maybe_generate()` slices `session.events[self._cursor:]` so processed events are extracted exactly once.

## 5. Gherkin Scenarios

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
