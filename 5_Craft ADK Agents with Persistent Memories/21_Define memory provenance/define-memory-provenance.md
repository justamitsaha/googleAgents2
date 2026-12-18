# Defining Memory Provenance: Lineage, Selective Revocation & Confidence Scoring

## Purpose of This Document

When long-term memories combine facts from CRM imports, explicit user forms, and casual chat hints, knowing *where* each claim came from—and *how trustworthy it remains over time*—becomes just as important as the fact itself. This guide explains **memory provenance**: source trust hierarchies, how parent `Memory` resources relate to child `MemoryRevision` snapshots across all three `memories.generate(...)` input modes, why selective source revocation outperforms blanket deletion, and how dynamic confidence decay keeps stale inferences out of LLM system prompts.

## What This Document Covers

1. **Source Trust Categories:** Comparing `bootstrapped`, `user_explicit`, `user_implicit`, and discouraged `tool_output` sources.
2. **`Memory` & `MemoryRevision` Lineage + Three `generate(...)` Modes:** Inspecting intermediate extractions across `direct_contents_source`, `vertex_session_source`, and `direct_memories_source`.
3. **Operational Curation (`Conflict Resolution`, `Selective Revocation`, `revisions_per_candidate_count`):** Handling source disagreements, revocations, and corroboration depth cleanly.
4. **Dynamic Confidence Decay, Active Pruning & System Prompt Injection:** Scoring corroboration + half-life decay and keeping confidence cues in the system prompt rather than user replies.
5. **Architecture & End-to-End Walkthrough:** Tracing [`memory_provenance.py`](memory_provenance.py), [`provenance_demo.py`](provenance_demo.py), [`specs/memory-provenance.md`](specs/memory-provenance.md), and [`tests/test_memory_provenance.py`](tests/test_memory_provenance.py).
6. **Local Verification:** Running the offline `unittest` suite and provenance demo.
7. **Applying These Principles From Scratch:** Designing auditable, revocable, confidence-aware memory stores in any new project.

---

## 1. Source Trust Categories

Not every input deserves equal permanence or authority:

| Source Tier | Default Weight | Characteristics & Guidance |
| :--- | :--- | :--- |
| **`bootstrapped`** *(CRM / internal systems)* | `0.95` | High trust; eliminates cold-start gaps for new users. |
| **`user_explicit`** *(forms / direct commands)* | `0.90` | High trust; explicit user confirmations override casual guesses. |
| **`user_implicit`** *(conversational inference)* | `0.65` | Moderate/lower trust; subject to override by authoritative data and time decay. |
| **`tool_output`** *(API responses)* | `0.25` | Low reliability and high staleness risk; **generating long-term memories from tool output is discouraged** (blocked by default—use short-term caching instead). |

---

## 2. `Memory` <-> `MemoryRevision` Lineage & Three Input Modes

Memory Bank models provenance as a two-level resource tree:
- **`Memory` (`.../memories/<id>`):** The current consolidated truth (`fact`, `scope`, `topics`, `create_time`, `update_time`), potentially synthesized from multiple sources.
- **`MemoryRevision` (`.../memories/<id>/revisions/<rev>`):** Child immutable snapshots recording `create_time`, optional `expire_time`, resulting `fact`, source metadata, and `extracted_memories=[IntermediateExtractedMemory(fact=...)]` captured *before* consolidation.

All three `memories.generate(...)` source modes feed into this lineage graph:
1. **`direct_contents_source`:** Raw events paired with an explicit `scope`; only memories sharing the exact `scope` consolidate (ideal for custom session stores).
2. **`vertex_session_source`:** Points to a platform session (`"session": "projects/.../sessions/..."`) and defaults to `scope={"user_id": session.user_id}` if omitted.
3. **`direct_memories_source`:** Passes pre-extracted facts (`{"direct_memories": [{"fact": "..."}]}`) so custom extractors or HITL pipelines still benefit from revisioned consolidation.

---

## 3. Operational Curation: Conflicts, Selective Revocation & Corroboration Depth

1. **Conflict resolution:** Competing claims for the same slot resolve deterministically by `(source_trust_weight, timestamp)`—so CRM `bootstrapped` truth (`city=Austin`) defeats earlier or later weak `user_implicit` guesses (`city=Chicago` / `Maybe Chicago`).
2. **Selective revocation on data removal:** Suppose a consolidated memory blended `tier=Enterprise` (from `"src-crm"`) with `seat=window; meal=vegetarian` (from `"src-chat-1"`). When `"src-crm"` is revoked, you **never blindly delete the entire `Memory`**. Instead, `revoke_source()` strips only `"src-crm"`'s `SourceContribution` records and **regenerates** the consolidated fact (`seat=window; meal=vegetarian`) alongside a new child `MemoryRevision`—deleting the parent `Memory` only if zero valid sources remain.
3. **Corroboration depth (`revisions_per_candidate_count`):** Setting higher inspection depth *(e.g., `10`)* lets consolidation see repeated consistent claims vs. one-time outliers, balanced against the extra token cost of inspecting longer revision histories.

---

## 4. Dynamic Confidence, Active Pruning & Inference Prompting

Confidence is **dynamic**, not a static write-time number:
- Multiple independent trusted sources raise confidence via a corroboration bonus (modeled in `score_confidence()` as `min(0.20, 0.05 * max(0, unique_sources - 1))`).
- Time decays older unrefreshed claims via an exponential half-life (`0.5 ** (age / half_life_seconds)`).
- **Active pruning targets (`prune_low_confidence`):** Time-decayed stale facts, uncorroborated weak inferences, and trivial misaligned notes are removed cleanly (`min_confidence=0.45`), while fresh high-trust memories survive.
- **Inference injection:** Supply curated facts **with their confidence scores** (`[confidence=0.9498]`) inside the **LLM system prompt** (`build_system_prompt_context()`) so the model weighs certainty internally rather than surfacing raw decimals to end users.

---

## 5. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    S1[direct_contents_source] & S2[vertex_session_source\ndefault user_id scope] & S3[direct_memories_source] --> Trust{Source Trust Tier\nBootstrapped > Explicit > Implicit > Tool}
    Trust --> Cons[Consolidation + revisions_per_candidate_count]
    Cons --> Mem[(Memory Resource\ncurrent consolidated fact)]
    Cons --> Rev[(Child MemoryRevisions\nIntermediateExtractedMemory snapshots)]

    Revoke[Revoke Source ID] -->|keep valid sources only| Cons
    Mem & Rev --> Conf[Dynamic Confidence\ntrust + corroboration - age decay]
    Conf -->|below threshold| Prune[Prune Stale / Low-Confidence]
    Conf -->|above threshold| Sys[Inject into LLM System Prompt]
```

Walk through the code and tests in this directory:

1. **Specification ([`specs/memory-provenance.md`](specs/memory-provenance.md)):** Defines SDD rationale, Mermaid lineage diagram, pinned `SOURCE_TRUST_WEIGHTS`, component guarantees, and five Gherkin acceptance scenarios.
2. **Core Provenance Engine ([`memory_provenance.py`](memory_provenance.py)):**
   - `Memory`, `MemoryRevision`, `IntermediateExtractedMemory`, and `SourceContribution` track parent state, child pre-consolidation snapshots, and source attribution.
   - `ProvenanceMemoryBank.generate()` validates `source_tier` (blocking `tool_output` by default), handles `vertex_session_source`, `direct_contents_source`, and `direct_memories_source`, resolves conflicts in `_consolidate_contributions()`, and appends numbered `/revisions/rev-<n>` records.
   - `revoke_source()` strips only the revoked `source_id` and regenerates surviving facts cleanly.
   - `score_confidence()`, `prune_low_confidence()`, and `build_system_prompt_context()` calculate corroboration + decay scores, evict stale records, and build system prompt blocks.
3. **Runnable Demo ([`provenance_demo.py`](provenance_demo.py)):** Verifies `tool_output` rejection, demonstrates implicit chat + bootstrapped CRM + explicit form merging into 3 revisions (`city=Austin; tier=Enterprise; seat=window`), selectively revokes `"crm-sync-01"` leaving `city=Chicago; seat=window`, builds `[confidence=0.9498]` system prompt context, and prunes stale records after 48 hours.
4. **Automated Tests ([`tests/test_memory_provenance.py`](tests/test_memory_provenance.py)):** `MemoryProvenanceTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python provenance_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryProvenanceTests` pass (`OK`).
- `provenance_demo.py` prints JSON confirming:
  - `tool_output_discouraged_blocked: true`
  - `fact_before_revoke: "city=Austin; tier=Enterprise; seat=window"` across `3` revisions
  - `revoke_summary` regenerating the surviving memory (with `deleted: []`) into `fact_after_revoke: "city=Chicago; seat=window"`
  - `fresh_system_prompt_block` carrying `[confidence=0.9498]`
  - `pruned_after_48h: 1`.

---

## 7. Applying These Principles From Scratch in Any New Project

To build trustworthy, auditable memory lineage in any brand-new project:

1. **Assign Explicit Trust Tiers to Every Memory Write:** Classify inputs (`bootstrapped`, `user_explicit`, `user_implicit`, `tool_output`) and reject transient `tool_output` writes from durable long-term storage by default.
2. **Persist Contribution Ledger + Revision Snapshots:** Store per-source claims alongside child `MemoryRevision` snapshots so you can audit why a fact changed and reconstruct state without re-running raw chat logs.
3. **Implement Selective Revocation Instead of Blanket Deletes:** When a user or system revokes a source ID, recompute affected memories from remaining valid contributions rather than deleting shared records outright.
4. **Compute Dynamic Confidence at Inference Time:** Combine source trust, independent corroboration, and age half-life at read time, pruning expired weak guesses before prompt assembly.
5. **Inject Confidence Into the System Prompt Only:** Let the model weigh `[confidence=...]` silently when reasoning, keeping internal scores hidden from conversational answers.
