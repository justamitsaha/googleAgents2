# Spec: Memory Anatomy, Organization Patterns, and Ingestion Mechanics

## 1. Background ("Why")

Unstructured text alone cannot serve every memory workload: core profile attributes (`job_status`, `technical_stack`) need O(1) contact-card lookups with strict enum validation rather than fuzzy vector queries, while episodic events and "remember this" notes belong in searchable collections or bounded rolling summaries.

Memory Bank enforces four deterministic boundaries so extracted memories remain trustworthy at scale:
- **Descriptive, schema-safe records:** Separating structured schemas (`UserProfile` validated via OpenAPI enums) from unstructured `MemoryRecord` items ensures updates consolidate deterministically (`full_time` -> `student`) instead of hallucinating invalid enum values.
- **Debounced stream ingestion (`IngestEvents`):** Buffering incoming events by `stream_id` and deduplicating by `event_id` avoids redundant LLM extraction calls on retries and waits until `event_count` crosses the configured threshold.
- **Strict scope keys (`user_id`, `session_id`, `app_id`):** Requiring an explicit scope tuple prevents user memories from bleeding across sessions or applications.
- **Explicit modality policy (`source_only` vs `retain_media`):** Distinguishing text-derived insights from retained `inline_data` / `file_data` attachments controls storage footprint and retrieval latency.

## 2. Visual Architecture

```mermaid
flowchart TB
    Events[Raw / Multimodal Events\ntext + inline_data + file_data] --> Ingest{Trigger Mode}
    Ingest -->|GenerateMemories\nimmediate| Ext[Memory Bank LLM Extractor]
    Ingest -->|IngestEvents\nevent_count rule + event_id dedup| Buf[(Stream Buffer)] -->|threshold reached| Ext

    Ext --> Org{Organization Pattern}
    Org -->|Structured Profile| Prof[(Schema Store: user-profile\nretrieve_profiles)]
    Org -->|Collections| Coll[(Natural Language Memories\nretrieve)]
    Org -->|Rolling Summary| Roll[(Single Evolving Summary)]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `uuid`, `json`, `unittest`)
- **Schema & API Reference:** Pydantic `BaseModel` / `model_json_schema()` pattern for `structured_memory_configs`; Vertex AI Agent Engine `.memories` surface (`generate`, `ingest_events`, `retrieve`, `retrieve_profiles`)
- **Enum Contract:** `JOB_STATUS_VALUES = {"unemployed", "part_time", "full_time", "student"}`

## 4. Technical Design

| Component | Role | Contract / Behavior |
| :--- | :--- | :--- |
| `build_user_profile_schema()` & `validate_against_schema()` | Structured schema & enum enforcement | Validates fields/types and rejects `job_status` values outside `JOB_STATUS_VALUES` with `ValueError` |
| `MemoryRecord` | Atomic Content + Metadata unit | Stores `memory_id`, `content`, `metadata` (`scope_level`, `knowledge_type`, `derivation`, `extraction`, `modality_mode`), `media_attachments` |
| `_AgentEnginesResource.create()` | Engine registration | Binds `structured_memory_configs` schema map (e.g., `"user-profile"`) and `multimodal_mode` |
| `_MemoriesResource.generate()` | Immediate LLM extraction | Updates structured profiles, appends collection records, extends rolling summary |
| `_MemoriesResource.ingest_events()` | Buffered & deduplicated ingestion | Deduplicates on `(engine, stream_id, event_id)`; fires `generate()` and clears buffer once `len(buf) >= event_count` |
| `_MemoriesResource.retrieve_profiles()` / `retrieve()` / `get_rolling_summary()` | Three organization readers | Serves structured profiles, unstructured collections, or pipe-joined rolling summary cleanly separated |

**Boundary Rules:**
1. Calling `ingest_events` with duplicate `event_id` values on the same `(engine, stream_id)` ignores duplicates without incrementing `buffered_events`.
2. `retrieve()` returns only unstructured `MemoryRecord` items for the requested scope, distinct from `retrieve_profiles()`.
3. `_norm_scope()` rejects empty scope dictionaries with `ValueError`.

## 5. Gherkin Scenarios

```gherkin
Feature: Memory Anatomy, Schemas, Triggered Ingestion, Scopes, and Modality

  Scenario: Structured user profile consolidation and enum validation via retrieve_profiles
    Given an Agent Engine configured with structured_memory_configs schema id "user-profile" including job_status Literal enum
    When events state name="Maya", technical_stack="ADK, Python", expertise_level="Senior", job_status="full_time"
    And later an update event revises job_status="student"
    Then retrieve_profiles returns one consolidated profile with job_status="student" and technical_stack="ADK, Python"
    And invalid enum values outside {"unemployed", "part_time", "full_time", "student"} are rejected

  Scenario: Collections vs Rolling Summary organization and Retrieve default behavior
    Given events covering two interactions plus an explicit "Remember: release freeze Friday"
    When generated into Memory Bank
    Then retrieve returns multiple self-contained collection records tagged explicit or implicit without returning the structured profile
    And rolling summary maintains a single evolving consolidated narrative across interactions

  Scenario: IngestEvents deduplicates by event_id and fires extraction when event_count is reached
    Given stream "my-custom-stream" with generation_trigger_config event_count=3
    When ingest_events receives "event-1" twice and then "event-2"
    Then total unique buffered events equal 2 and generation has NOT triggered yet
    When "event-3" arrives reaching event_count=3
    Then extraction runs automatically and clears the pending stream buffer

  Scenario: Isolating memory scopes across user, session, and app levels
    Given memories saved under user scope {"user_id": "123"}, session scope {"session_id": "s1"}, and app scope {"app_id": "partner_app"}
    When retrieving with scope {"user_id": "123"} vs {"session_id": "s2"} vs {"app_id": "partner_app"}
    Then each scope returns strictly matching records while app scope stays visible globally

  Scenario: Multimodal source insights vs retaining multimodal content
    Given an event containing text "This is my dog" and file_data "gs://cloud-samples-data/generative-ai/image/dog.jpg"
    When ingested in source_only mode
    Then the created memory holds a derived textual insight with zero stored binary media references
    When ingested in retain_media mode
    Then the created memory retains the multimodal file_uri and mime_type reference directly
```
