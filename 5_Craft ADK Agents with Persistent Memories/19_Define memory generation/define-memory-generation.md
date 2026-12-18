# Defining Autonomous Memory Generation: ETL Pipeline, Triggers & ADK Integration

## Purpose of This Document

Deciding *what* memory looks like is only half the problem—you also need a reliable pipeline deciding **when** memories are generated, **how** raw noise is filtered before storage, and **where** generation runs without slowing down live chat turns. This guide explains the four-stage LLM-driven memory ETL pipeline, compares immediate `GenerateMemories` calls against stream-buffered `IngestEvents` triggers, weighs trigger-cadence cost vs. freshness tradeoffs, and shows how ADK's `CallbackContext` and `ToolContext` integrate Memory Bank seamlessly.

## What This Document Covers

1. **The Four-Stage LLM-Driven ETL Pipeline:** Ingestion, extraction & topic filtering, self-editing consolidation (with metadata merging), and durable storage.
2. **Synchronous/Async `GenerateMemories` vs. Streaming `IngestEvents`:** Non-blocking `wait_for_completion=False`, `event_id` deduplication, `60s`-aligned trigger rules, and the 24-hour failsafe flush.
3. **Trigger Cadence Tradeoffs & Delta Checkpointing:** Balancing latency, LLM cost, and freshness across session-end, turn-cadence, real-time, and explicit triggers.
4. **Memory-as-a-Tool (`direct_contents_source` vs. `direct_memories_source`) & ADK Callbacks:** How ADK's `add_session_to_memory` and `search_memory` wire into agent lifecycles.
5. **Architecture & End-to-End Walkthrough:** Mapping concepts onto [`memory_generation_pipeline.py`](memory_generation_pipeline.py), [`memory_generation_demo.py`](memory_generation_demo.py), [`specs/memory-generation-pipeline.md`](specs/memory-generation-pipeline.md), and [`tests/test_memory_generation_pipeline.py`](tests/test_memory_generation_pipeline.py).
6. **Local Verification:** Running the offline `unittest` suite and async demo.
7. **Applying These Principles From Scratch:** Building asynchronous, deduplicated memory pipelines in any new project.

---

## 1. Four-Stage LLM-Driven ETL Pipeline

Every time memories are generated from dialogue, Memory Bank executes a four-stage Extract–Transform–Load pipeline:

1. **Ingestion:** Your app submits raw turn history (`events`) or pre-extracted facts to the memory manager.
2. **Extraction & filtering:** An extraction LLM scans events for facts matching configured topics and discards chitchat (*"Just saying hi!"* yields zero candidates).
3. **Consolidation ("self-edit"):** A consolidation LLM resolves conflicts and deduplicates against existing user memories—adding new facts, updating revised values, or deleting invalidated records. Typed metadata (`string_value`, `double_value`, `bool_value`, `timestamp_value`) merges cleanly when `metadata_merge_strategy="MERGE"` is configured.
4. **Storage:** Consolidated `ConsolidatedMemory` records persist in durable storage ready for scoped retrieval.

---

## 2. `GenerateMemories` (Immediate / Async) vs. `IngestEvents` (Stream-Triggered)

| Mode | How It Executes | Key Controls |
| :--- | :--- | :--- |
| **`GenerateMemories`** | Triggers ETL immediately (e.g., at session end or explicit command). In production, usually passes `config={"wait_for_completion": False}` to offload LLM latency into a `BackgroundOperation`. | `direct_contents_source` vs. `direct_memories_source`, `metadata_merge_strategy="MERGE"`, `wait_for_completion=False` |
| **`IngestEvents`** | Buffers events continuously per `stream_id`, deduplicates duplicate `event_id` entries, and flushes only when a `generation_trigger_config.generation_rule` fires. | `event_count`, `idle_duration` *(multiple of 60s)*, `fixed_interval` *(multiple of 60s)*, `force_flush`, plus a **24-hour (`86400s`) safety auto-flush** for abandoned sessions |

Enforcing `idle_duration` and `fixed_interval` as positive multiples of `60` seconds protects downstream polling and scheduler intervals from sub-minute storms, while `event_id` deduplication guarantees client retries never create duplicate extraction runs.

---

## 3. Trigger Cadence Tradeoffs & Delta Checkpointing

Choosing when to trigger generation involves four common strategies: **session completion**, **turn cadence** (every *N* turns), **real-time** (every turn), or **explicit user commands**.

- **High frequency (every turn):** Maximizes freshness and captures fine-grained nuance immediately, at higher LLM cost and token volume.
- **Low frequency (every *N* turns or session end):** Cuts LLM calls dramatically, though larger batches require summarizing across multiple turns.
- **Golden rule:** Always checkpoint or deduplicate (`CadenceController` advancing `_cursor` after each flush) so already-consolidated turns are never re-extracted on later triggers.

---

## 4. Memory-as-a-Tool & ADK Lifecycle Integration

### Two Tool Input Patterns in `GenerateMemories`
1. **Pattern A — Memory Bank extracts (`direct_contents_source`):** Pass turn events (`{"events": [{"content": user_content}]}`) and let Memory Bank's extractor filter noise and consolidate facts.
2. **Pattern B — Agent extracts (`direct_memories_source`):** When your agent or tool already parsed a clean fact, pass `{"direct_memories": [{"fact": query}]}` under `scope={"user_id": ..., "app_name": ...}`. Memory Bank **skips Stage 2 extraction** (saving an LLM call) and proceeds straight to Stage 3 consolidation.

### ADK Callbacks & Retrieval Tools (`VertexAiMemoryBankService`)
At the end of an agent invocation or session, ADK's `CallbackContext` triggers `GenerateMemories` across session events in two lines:

```python
async def add_session_to_memory_callback(callback_context: CallbackContext):
    await callback_context.add_session_to_memory()
    return None
```

During subsequent turns, `ToolContext.search_memory(query)` (used directly or wrapped by ADK's `LoadMemoryTool` / `PreloadMemoryTool`) runs `RetrieveMemories` scoped strictly to `(app_name, user_id)`.

---

## 5. Architecture & End-to-End Walkthrough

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

Inspect each file in the lesson to trace the implementation:

1. **Specification ([`specs/memory-generation-pipeline.md`](specs/memory-generation-pipeline.md)):** Defines the SDD background, Mermaid diagram, pinned timer invariants (`TWENTY_FOUR_HOURS_SEC`, 60-second rule validation), component contracts, and five Gherkin scenarios.
2. **Core Pipeline ([`memory_generation_pipeline.py`](memory_generation_pipeline.py)):**
   - `MemoryGenerationBank` implements the 4-stage ETL (`_run_etl()`), skips Stage 2 extraction when `direct_memories_source` is supplied (verified via `stats.extraction_llm_calls`), cumulatively merges metadata when `metadata_merge_strategy="MERGE"`, and supports `wait_for_completion=False` via `BackgroundOperation` + `flush_background_operations()`.
   - `ingest_events()` and `check_stream_timers()` deduplicate `event_id` values (`stats.deduplicated_skips`), reject `idle_duration` / `fixed_interval` values not divisible by `60`, and enforce `TWENTY_FOUR_HOURS_SEC` (`auto_flush_24h`).
   - `VertexAiMemoryBankService`, `CallbackContext`, and `ToolContext` model ADK's `add_session_to_memory()` and scoped `search_memory()` hooks.
   - `CadenceController` slices `session.events[self._cursor :]` at each `turn_number % cadence_turns == 0` checkpoint so zero events are processed twice.
3. **Async Demo ([`memory_generation_demo.py`](memory_generation_demo.py)):** Runs all five behaviors in sequence—deferred `wait_for_completion=False`, `direct_memories_source` + `MERGE` metadata, `ingest_events` deduplication + 24h failsafe, `CallbackContext` / `ToolContext` roundtrip, and `CadenceController` (`[false, true, false, true]`).
4. **Automated Tests ([`tests/test_memory_generation_pipeline.py`](tests/test_memory_generation_pipeline.py)):** `MemoryGenerationTests(unittest.IsolatedAsyncioTestCase)` maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline async unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python memory_generation_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryGenerationTests` pass (`OK`).
- `memory_generation_demo.py` outputs JSON showing:
  - `bg_before_flush_count: 0`, `bg_done_after_flush: true`, and `after_flush_facts: ["Favorite color is blue."]`
  - `deduplicated_skips: 1` and `failsafe_24h_reason: "auto_flush_24h"`
  - `adk_retrieved: ["Project stack is ADK + Vertex AI."]`
  - `cadence_turn_triggers: [false, true, false, true]`.

---

## 7. Applying These Principles From Scratch in Any New Project

To build resilient, low-latency memory generation into any new agent service:

1. **Offload Generation From Live User Responses:** Set `wait_for_completion=False` (or enqueue a background task) on production `GenerateMemories` calls so users never wait on consolidation LLMs.
2. **Use `direct_memories_source` Whenever Tools Already Know the Fact:** Skip redundant extraction LLM calls by letting explicit tools submit `direct_memories` straight to consolidation.
3. **Enforce `event_id` Deduplication & Timer Validation on Streams:** Deduplicate retries on `(stream_id, event_id)`, validate `60s` multiples upfront, and preserve a 24-hour failsafe flush so abandoned conversations never drop buffered state.
4. **Merge Typed Metadata Cumulatively:** Set `metadata_merge_strategy="MERGE"` when combining provenance tags across updates so newly added flags don't wipe earlier attributes.
5. **Checkpoint Turn Cadence Triggers:** Track a cursor over `session.events` and verify offline tests confirm `events_processed` equals total turns without double-processing.
