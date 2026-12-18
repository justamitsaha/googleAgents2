# Defining Memory Consolidation: Workflow, Metadata Strategies & `allowed_topics`

## Purpose of This Document

Extracting memories without consolidating them leaves your agent drowning in paraphrased duplicates, stale preferences, and contradictory facts. This guide explains the **four real-world problems memory consolidation solves**, walks through the **three-step consolidation workflow** (`retrieve candidates -> LLM analysis -> atomic transaction`), and shows how **`metadata_merge_strategy`** (`MERGE`, `OVERWRITE`, `REQUIRE_EXACT_MATCH`) and per-request **`allowed_topics`** give you fine-grained control over how existing memories evolve or stay isolated.

## What This Document Covers

1. **Four Problems Consolidation Solves:** Deduplication, conflict resolution, information evolution, and relevance decay.
2. **The Three-Step Consolidation Workflow:** Candidate retrieval, LLM analysis (`ADD`, `UPDATE`, `DELETE`), and transactional commits with provenance logging.
3. **Metadata Merge Strategies (`MERGE`, `OVERWRITE`, `REQUIRE_EXACT_MATCH`):** Protecting multi-channel/tenant boundaries alongside typed metadata (`string_value`, `double_value`, `bool_value`, `timestamp_value`).
4. **Per-Request Topic Scoping (`allowed_topics`):** Overriding configured extraction topics on a single `generate(...)` call.
5. **Architecture & End-to-End Walkthrough:** Tracing [`memory_consolidation.py`](memory_consolidation.py), [`consolidation_demo.py`](consolidation_demo.py), [`specs/memory-consolidation.md`](specs/memory-consolidation.md), and [`tests/test_memory_consolidation.py`](tests/test_memory_consolidation.py).
6. **Local Verification:** Running the offline `unittest` suite and consolidation demo.
7. **Applying These Principles From Scratch:** Implementing transactional memory self-editing in any new project.

---

## 1. Four Problems Consolidation Solves

Without consolidation, append-only memory stores suffer four predictable failures:

1. **Information duplication:** Equivalently phrased facts across sessions (*"I need a flight to NYC"* and *"I'm planning a trip to New York"*) map to one consolidated memory instead of polluting retrieval results with duplicates.
2. **Conflicting information:** When a user switches preferences (such as window seat → aisle seat), older contradicted claims are superseded cleanly rather than retrieved alongside the new choice.
3. **Information evolution:** Coarse early interests absorb richer nuance over time (*"Interested in marketing"* evolves into *"Leading Q4 marketing launch project"*).
4. **Relevance decay:** Outdated records are removed via newer-fact priority or deterministic TTL expiration (`PRUNE_TTL`).

---

## 2. The Three-Step Consolidation Workflow

Every `generate(...)` pass turns new insights into safe storage mutations through three steps:

1. **Perform retrieval & candidate selection:** Prune expired entries first, then retrieve semantically related memories matching the new insight as candidate targets.
2. **Execute LLM-driven analysis:** Compare each candidate against incoming knowledge—filtered by `metadata_merge_strategy`—to decide whether to `ADD` a fresh record, `UPDATE`/`MERGE` an existing record, or `DELETE` an invalidated claim.
3. **Execute transaction:** Commit the update atomically alongside a provenance `TransactionLogEntry` recording operation, reason, timestamps, and previous/new content.

---

## 3. Metadata Merge Strategies (`metadata_merge_strategy`)

Typed metadata (`string_value`, `double_value`, `bool_value`, `timestamp_value`) often carries provenance, confidence scores, ownership, or environment tags. How consolidation updates metadata is governed by `metadata_merge_strategy`:

| Strategy | Behavior on Update | When to Use |
| :--- | :--- | :--- |
| **`MERGE`** *(Default)* | Combines existing and incoming metadata dictionaries; colliding keys overwrite with incoming values. | Enriching records with cumulative timestamps, review flags, or confidence scores across channels. |
| **`OVERWRITE`** | Replaces the candidate's entire existing metadata dictionary with incoming metadata. | Replacing stale tags wholesale when ownership or tier resets. |
| **`REQUIRE_EXACT_MATCH`** | Consolidates **only** with candidates whose existing metadata equals incoming metadata identically; mismatches stay untouched and produce a separate `ADD`. | Isolating memories by environment, tenant, or channel (`"web"` vs. `"mobile"`) so separate scopes never overwrite each other. |

---

## 4. Per-Request Topic Scoping (`allowed_topics`)

Sometimes an individual endpoint or turn should extract only a narrow slice of your globally configured topics. Passing `allowed_topics` overrides extraction for that single `generate(...)` request using `managed_memory_topic` and/or `custom_memory_topic_label`:

```python
client.agent_engines.memories.generate(
    ...,
    config={
        "allowed_topics": [
            {"managed_memory_topic": "USER_PERSONAL_INFO"},
            {"custom_memory_topic_label": "business_feedback"},
        ]
    },
)
```

In this mode, travel preferences or unrelated details in the same utterance are skipped while matching `USER_PERSONAL_INFO` and `"business_feedback"` memories extract normally.

---

## 5. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Req[GenerateMemories Request\nallowed_topics + metadata + strategy] --> Filter[Filter Extraction by allowed_topics]
    Filter --> Cand[1. Retrieve Similar Candidates]
    Cand --> Strategy{2. metadata_merge_strategy}
    Strategy -->|MERGE / OVERWRITE| Elig[All Semantic Candidates Eligible]
    Strategy -->|REQUIRE_EXACT_MATCH| Exact{Metadata Equal?}
    Exact -->|No| AddNew[Keep Candidate Untouched -> ADD Separate Memory]
    Exact -->|Yes| Analyze
    Elig --> Analyze[LLM Analysis: Dedup / Conflict / Evolution / Decay]
    Analyze --> Tx[3. Transactional Commit\nADD / UPDATE / DELETE + Metadata + Provenance]
```

Walk through the implementation files in this lesson:

1. **Specification ([`specs/memory-consolidation.md`](specs/memory-consolidation.md)):** Captures the SDD background, Mermaid transaction flow, strategy invariants (`MERGE`, `OVERWRITE`, `REQUIRE_EXACT_MATCH`), component design, and five Gherkin scenarios.
2. **Core Engine ([`memory_consolidation.py`](memory_consolidation.py)):**
   - `ConsolidatedRecord` and `TransactionLogEntry` model persisted state plus full `ADD`, `UPDATE`, `DELETE`, and `PRUNE_TTL` audit history.
   - `_merge_metadata()` implements `MERGE`, `OVERWRITE`, and `REQUIRE_EXACT_MATCH`, raising `ValueError` on invalid strategies.
   - `ConsolidationEngine` prunes expired TTL records before candidate retrieval (`_prune_expired()`), restricts insights with `_resolve_allowed_topics()`, filters candidates under `REQUIRE_EXACT_MATCH` (`c.metadata == incoming_meta`), and commits atomic updates.
3. **Runnable Demo ([`consolidation_demo.py`](consolidation_demo.py)):** Exercises NYC/New York deduplication under `MERGE` metadata, marketing interest evolution, `REQUIRE_EXACT_MATCH` channel isolation (`"web"` vs. `"mobile"`), `allowed_topics` topic restriction, and TTL expiry from 5 active records down to 0.
4. **Automated Tests ([`tests/test_memory_consolidation.py`](tests/test_memory_consolidation.py)):** `MemoryConsolidationTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python consolidation_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryConsolidationTests` pass (`OK`).
- `consolidation_demo.py` prints JSON confirming:
  - `nyc_dedup_ops: ["ADD", "UPDATE"]` (one deduplicated NYC/New York entry)
  - `evolution_op: "UPDATE"` (marketing interest evolved cleanly)
  - `exact_match_miss_op: "ADD"` (`REQUIRE_EXACT_MATCH` refused to overwrite mismatched `"web"` metadata with `"mobile"`)
  - `restricted_allowed_topics_keys: ["custom:business_feedback"]`
  - `active_count_before_ttl: 5` and `active_count_after_ttl: 0`.

---

## 7. Applying These Principles From Scratch in Any New Project

To keep long-term memory clean and conflict-free in any brand-new project:

1. **Canonicalize Before Writing:** Pair extraction with semantic candidate retrieval so paraphrases (`NYC` / `New York`) update one canonical key instead of accumulating duplicates.
2. **Choose Explicit Metadata Boundaries:** Use `MERGE` for additive timestamps/flags, `OVERWRITE` for state resets, and `REQUIRE_EXACT_MATCH` whenever environment or channel isolation must be strict.
3. **Emit Immutable Audit Records:** Log `previous_content`, `new_content`, and transition reasons (`ADD`, `UPDATE`, `DELETE`, `PRUNE_TTL`) on every consolidation commit so bad merges can be debugged easily.
4. **Expose Per-Request `allowed_topics`:** Allow specialized endpoints to narrow extracted topics on demand without maintaining duplicate memory stores.
5. **Prune Expired Records Before Candidate Selection:** Always evict records past `expires_at` prior to consolidation and retrieval, backed by deterministic offline timestamp tests.
