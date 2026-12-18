# Anatomy of Agent Memory: Classification, Patterns & Ingestion

## Purpose of This Document

When designing long-term agent memory, dumping raw text into one flat vector store quickly breaks down: user attributes go stale without schema consolidation, duplicate retries trigger needless LLM calls, and mixed scopes leak private facts. This guide breaks down the **anatomy of a memory record** (Content + Metadata), how memories are classified across **knowledge types, derivation, extraction location, scopes, and modality**, and how Memory Bank organizes them into **Structured User Profiles**, **Collections**, and **Rolling Summaries** using `GenerateMemories` and `IngestEvents`.

## What This Document Covers

1. **The Anatomy of a Memory Unit:** Content (structured vs. unstructured) paired with descriptive metadata.
2. **Classification Axes:** Knowledge types (Semantic, Episodic, Procedural), derivation (Explicit vs. Implicit), extraction location (Internal vs. External), Scopes, and Multimodal modes.
3. **Three Organization Patterns:** Comparing Structured User Profiles, Collections, and Rolling Summaries—plus consolidation timing.
4. **Extraction & Retrieval Mechanics (`GenerateMemories` vs. `IngestEvents`):** Schema setup, buffered deduplicated event streams, and multimodal payloads.
5. **Architecture & End-to-End Walkthrough:** Tracing [`memory_anatomy.py`](memory_anatomy.py), [`memory_anatomy_demo.py`](memory_anatomy_demo.py), [`specs/memory-anatomy.md`](specs/memory-anatomy.md), and [`tests/test_memory_anatomy.py`](tests/test_memory_anatomy.py).
6. **Local Verification:** Running the offline `unittest` suite and JSON demo.
7. **Applying These Principles From Scratch:** Designing schemas, trigger rules, and modality policies in any new project.

---

## 1. Anatomy of a Memory *(Descriptive, Not Predictive)*

Every stored memory is a descriptive record made of two parts:
- **Content** *(framework-agnostic payload)*:
  - **Structured:** Universal `dict` / JSON obeying an explicit schema (for example, `{"seat_preference": "Window"}` or a validated `UserProfile`).
  - **Unstructured:** A concise natural-language statement summarizing an interaction or preference (`"The user prefers a window seat."`).
- **Metadata:** Lightweight string tags capturing `memory_id`, `scope_level`, `knowledge_type`, `derivation`, `extraction`, and `modality_mode` so retrieval and governance stay deterministic.

---

## 2. Classification Axes: Types, Creation, Scopes & Modality

Understanding these five axes determines *where* a memory belongs and *how* it should be stored:

| Axis | Categories | Meaning & Example |
| :--- | :--- | :--- |
| **Knowledge Type** | **Semantic** (*"What is true"*)<br>**Episodic** (*"What happened"*)<br>**Procedural** (*"How to do it"*) | Timeless facts (`job_status="student"`) vs. time-bound episodes (`last session`, media events) vs. workflows/tool strategies (`how to run tool`). |
| **Derivation** | **Explicit** vs. **Implicit** | Direct user command (*"Remember: release freeze Friday"*) vs. inferred naturally during conversation. |
| **Extraction Location** | **Internal** vs. **External** | Simple extraction inside the agent runtime vs. dedicated services (Gemini Memory Bank, Mem0, Zep) providing semantic search, entity extraction, and auto-summarization. |
| **Scope** | **User** (`user_id`)<br>**Session** (`session_id`)<br>**Application** (`app_id`) | Cross-session user personalization vs. single-session compaction vs. shared global instructions/playbooks. |
| **Multimodal Mode** | **`source_only`** *(common)*<br>**`retain_media`** *(advanced)* | Extract a textual insight from image/audio/video without keeping binaries vs. attaching `inline_data` / `file_data` references directly on the record. |

---

## 3. Three Organization Patterns

Different questions call for different memory shapes:

| Pattern | Per-User Cardinality | Best For | Consolidation Timing | Reader Operation |
| :--- | :--- | :--- | :--- | :--- |
| **Structured User Profile** | One continuously updated contact-card record per schema | Low-latency attribute lookup (`name`, `technical_stack`, `job_status`) | **Generation-time** (LLM validates and overwrites schema fields on save) | `retrieve_profiles` |
| **Collections** | Multiple self-contained natural-language records | Searching unstructured pools of topic/goal events | **Retrieval-time** (filtered and ranked when queried) | `retrieve` *(default)* |
| **Rolling Summary** | Single evolving narrative summary | Compacting long relationship histories with bounded tokens | **Both generation & retrieval time** | Rolling summary reader (`get_rolling_summary`) |

---

## 4. Schemas, `GenerateMemories` & `IngestEvents`

### Defining Structured Memory Schemas
Define core user attributes with Pydantic and attach `UserProfile.model_json_schema()` inside `structured_memory_configs` when registering an Agent Engine:

```python
class UserProfile(BaseModel):
    name: str = Field(description="Name of the user.")
    technical_stack: str = Field(description="Comma-separated tools/languages.")
    primary_goal: str = Field(description="Main objective pursued.")
    expertise_level: str = Field(description="Junior, Senior, etc.")
    job_status: Literal["unemployed", "part_time", "full_time", "student"]

schema_config = {"id": "user-profile", "memory_schema": UserProfile.model_json_schema()}
agent_engine = client.agent_engines.create(
    config={"context_spec": {"memory_bank_config": {"structured_memory_configs": [{"schema_configs": [schema_config]}]}}}
)
result = client.agent_engines.memories.retrieve_profiles(
    name=agent_engine.api_resource.name,
    scope={"user_id": "123"},
)
```

Strict enum constraints (such as `JOB_STATUS_VALUES`) fail fast with `ValueError` if an update attempts an invalid status outside the allowed set.

### Immediate Extraction (`generate`) vs. Buffered Streams (`ingest_events`)
- **`GenerateMemories` (`generate`):** Immediately runs extraction and updates profiles, collections, and rolling summaries for the supplied `events`.
- **`IngestEvents` (`ingest_events`):** Buffers `direct_contents_source` events keyed by `stream_id`, **deduplicates repeated `event_id` entries**, and triggers extraction automatically only when `generation_trigger_config` (for instance `{"generation_rule": {"event_count": 10}}`) reaches its threshold—draining the buffer cleanly afterward.
- **Multimodal parts inside events:** Pass `{"inline_data": {"mime_type": "image/jpeg", "data": ...}}` or `{"file_data": {"file_uri": "gs://...", "mime_type": "image/jpeg"}}` inside `parts`.

---

## 5. Architecture & End-to-End Walkthrough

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

Inspect each file in the lesson to see how these boundaries work in code:

1. **Specification ([`specs/memory-anatomy.md`](specs/memory-anatomy.md)):** Captures the SDD background, Mermaid ingestion flow, schema enums, component guarantees, and five Gherkin scenarios.
2. **Core Implementation ([`memory_anatomy.py`](memory_anatomy.py)):**
   - `build_user_profile_schema()` and `validate_against_schema()` enforce the OpenAPI field types and `JOB_STATUS_VALUES` enum (`unemployed`, `part_time`, `full_time`, `student`).
   - `MemoryRecord` models each atomic unit (`content`, `metadata`, `media_attachments`).
   - `_MemoriesResource` simulates `generate()`, `ingest_events()` (with `(engine, stream_id, event_id)` deduplication and `event_count` threshold firing), `retrieve_profiles()`, `retrieve()`, and `get_rolling_summary()`.
   - `_norm_scope()` isolates `user_id`, `session_id`, and `app_id` scopes (raising `ValueError` on empty scopes), while `_format_multimodal_content()` implements `source_only` vs. `retain_media`.
3. **Runnable Demo ([`memory_anatomy_demo.py`](memory_anatomy_demo.py)):** Configures `user-profile`, feeds two events through `ingest_events` with `event_count=2` (revising `job_status` from `"full_time"` to `"student"` and tagging `"Remember: release freeze is Friday"` as `explicit`), and compares `source_only` vs. `retain_media` on a `gs://.../dog.jpg` image event.
4. **Automated Tests ([`tests/test_memory_anatomy.py`](tests/test_memory_anatomy.py)):** `MemoryAnatomyTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python memory_anatomy_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryAnatomyTests` pass (`OK`).
- `memory_anatomy_demo.py` prints JSON confirming:
  - `batch1_triggered: false` and `batch2_triggered: true` once `event_count=2` is met
  - `consolidated_profile` merged into one object with `job_status: "student"` while preserving `technical_stack: "ADK, Python"`
  - `collection_derivations: ["implicit", "explicit"]`
  - `multimodal_source_attachments: 0` in `source_only` mode vs. `multimodal_content_attachments: 1` in `retain_media` mode.

---

## 7. Applying These Principles From Scratch in Any New Project

To design clean, scalable memory schemas and ingestion pipelines in any new agent project:

1. **Separate Fast Schema Fields from Unstructured Collections:** Put deterministic contact-card fields (`name`, `job_status`, `technical_stack`) in a JSON/Pydantic schema with strict enums, and keep open-ended facts or episodic notes in searchable collections.
2. **Tag Every Memory with Descriptive Metadata:** Attach `scope_level`, `knowledge_type`, and `derivation` metadata on creation so downstream filtering does not rely solely on embedding similarity.
3. **Debounce Extraction with `ingest_events` & `event_id`:** For chatty streams or flaky webhooks, deduplicate on `event_id` and batch extraction behind an `event_count` trigger instead of calling LLM extraction per message.
4. **Enforce Explicit Scope Keys:** Require a non-empty scope (`user_id`, `session_id`, or `app_id`) at every read and write boundary so cross-tenant leaks fail fast.
5. **Default Multimodal Memories to `source_only`:** Extract concise text insights from images or audio by default, reserving `retain_media` for workflows that truly need raw binary/GCS references recalled later.
