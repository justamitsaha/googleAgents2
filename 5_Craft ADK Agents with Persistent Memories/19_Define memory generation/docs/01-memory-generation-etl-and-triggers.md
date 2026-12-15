# Memory Generation ETL Pipeline & Triggering Modes

## 1. Four-Stage LLM-Driven ETL Pipeline
1. **Ingestion**: Client sends raw conversation history (`events`) or pre-extracted facts to the memory manager.
2. **Extraction & filtering**: LLM extracts only facts matching configured topics; off-topic dialogue yields zero memories.
3. **Consolidation**: LLM "self-edits" against existing memories via conflict resolution and deduplication (merge/update, delete invalidated records, or add novel facts).
4. **Storage**: Writes consolidated records to durable storage (vector DB or knowledge graph).

## 2. Synchronous `GenerateMemories` vs Streaming `IngestEvents`
- **`GenerateMemories`**: Triggers extraction immediately (e.g., session end); production calls almost always pass `config={"wait_for_completion": False}` to run asynchronously in the background. Supports typed `metadata` (`string_value`, `double_value`, `bool_value`, `timestamp_value`) with `metadata_merge_strategy="MERGE"`.
- **`IngestEvents`**: Buffers continuous events per `stream_id`, deduplicates via `event_id`, and triggers when a `generation_trigger_config.generation_rule` fires:
  - `event_count`: Flush when unique buffered events reach threshold.
  - `idle_duration`: Flush after *N* idle seconds (**multiple of 60**).
  - `fixed_interval`: Poll and process deltas every *N* seconds (**multiple of 60**).
  - `force_flush`: Flush all buffered events immediately.
  - **24-hour failsafe**: Any unflushed stream auto-flushes 24 hours after the first ingested event (covers abandoned sessions).

## 3. Trigger Cadence Tradeoffs
- Strategies: **Session completion**, **Turn cadence** (every *N* turns), **Real-time** (every turn), or **Explicit command**.
- **Tradeoff**: Frequent triggers maximize freshness/detail at higher LLM + DB cost and latency; infrequent triggers lower cost but force larger multi-turn summarization; always deduplicate so events aren't re-processed.
