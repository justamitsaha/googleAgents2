# Organization Patterns & Memory Bank APIs

## 1. Semantic Memory Organization Patterns
| Pattern | Per-User Cardinality | Best For | Consolidation Timing |
|---|---|---|---|
| **Structured User Profile** | One continuously updated contact-card record per schema | Low-latency lookup of core attributes (name, stack, preferences) | **Generation-time** (LLM consolidates & updates schema fields on save) |
| **Collections** | Multiple self-contained natural-language memories | Searching larger unstructured pools of goal/topic events | **Retrieval-time** (filtered/ranked on query) |
| **Rolling Summary** | Single evolving relationship summary | Compacting long histories while bounding tokens | **Both generation & retrieval time** |

## 2. Extraction & Retrieval Operations
- **`GenerateMemories`** *(immediate)* vs **`IngestEvents`** *(rule-triggered)*: Both ingest session events and use an LLM to extract & consolidate structured profiles and natural-language memories; `IngestEvents` waits until a `generation_trigger_config` criterion (e.g., `event_count: 10`) is met and supports `event_id` deduplication.
- **`retrieve_profiles`**: Returns the latest consolidated structured profile(s) mapped to each uploaded schema under `scope`.
- **`retrieve`**: Returns unstructured collection memories for `scope` (default).
