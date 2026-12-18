# Spec: Memory Provenance, Revisions, Selective Revocation, and Confidence Scoring

## 1. Background ("Why")

Consolidated memories rarely come from one clean turn—they blend CRM records, explicit user forms, and implicit chat inferences over weeks. Without explicit **provenance lineage**, three serious failures happen: transient API/tool glitches pollute long-term memory, deleting one compromised or withdrawn source wipes unrelated user facts blended into the same `Memory`, and stale low-trust guesses linger forever with equal weight to corroborated truth.

Memory Bank's provenance design prevents all three via deterministic lineage tracking:
- **Trust hierarchy & tool isolation:** Ranking `bootstrapped` (`0.95`) > `user_explicit` (`0.90`) > `user_implicit` (`0.65`) > `tool_output` (`0.25`)—and rejecting `tool_output` by default—keeps noisy runtime results in short-term cache rather than long-term memory.
- **Lineage snapshots (`Memory` -> `MemoryRevision` + `SourceContribution`):** Recording every contributing `source_id` enables **selective revocation**, regenerating surviving claims cleanly instead of blanket-deleting blended records.
- **Corroboration + half-life confidence decay:** Scaling confidence by trusted corroboration (`min(0.20, 0.05 * (unique_sources - 1))`) and age half-life (`86400s`) prunes stale low-trust guesses while keeping confidence hints inside the LLM system prompt rather than user-facing text.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `datetime`, `dataclasses`, `uuid`, `json`, `unittest`)
- **Trust Weights (`SOURCE_TRUST_WEIGHTS`):** `bootstrapped=0.95`, `user_explicit=0.90`, `user_implicit=0.65`, `tool_output=0.25`
- **Defaults:** `revisions_per_candidate_count=10`, `allow_tool_memory_generation=False`, `half_life_seconds=86400.0`, `min_confidence=0.45`

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `Memory` & `MemoryRevision` | Parent/child lineage hierarchy | `Memory` tracks consolidated `fact`, `scope`, `revisions`, `contributions`; child `MemoryRevision` captures `IntermediateExtractedMemory` snapshots |
| `SourceContribution` | Granular attribution ledger | Associates `(source_id, source_tier, claim, value, timestamp)` for conflict resolution & selective revocation |
| `ProvenanceMemoryBank.generate()` | Multi-source generator | Accepts `direct_contents_source`, `vertex_session_source` (defaulting `scope={"user_id": ref.user_id}`), or `direct_memories_source`; rejects `tool_output` unless allowed |
| `revoke_source()` | Selective revocation | Removes contributions for `source_id`; deletes `Memory` only if surviving claims are empty, otherwise recomputes `fact` and appends a `MemoryRevision` |
| `score_confidence()` & `prune_low_confidence()` | Dynamic decay & hygiene | Computes `(base_trust + corroboration_bonus) * 0.5**(age / half_life)` capped at `1.0` and removes entries `< min_confidence` |
| `build_system_prompt_context()` | Prompt injection builder | Formats surviving facts with `[confidence=...]` strictly for system prompt injection |

**Lineage & Trust Invariants:**
1. Calling `generate()` with `source_tier="tool_output"` raises `ValueError` when `allow_tool_memory_generation=False`.
2. Conflict resolution compares `(SOURCE_TRUST_WEIGHTS[tier], timestamp)` within the last `revisions_per_candidate_count` contributions so higher trust defeats weaker recent guesses.
3. `vertex_session_source` without explicit `scope` binds automatically to `{"user_id": session.user_id}`.

## 5. Gherkin Scenarios

```gherkin
Feature: Memory Provenance Tracking, Lineage Curation, and Dynamic Confidence

  Scenario: Tracking Memory and MemoryRevision lineage across all three generate source modes
    Given a Vertex Session belonging to user "u-123"
    When memories.generate runs via vertex_session_source without explicit scope
    Then scope defaults to {"user_id": "u-123"} and creates a Memory with child MemoryRevision including IntermediateExtractedMemory
    When additional updates arrive via direct_contents_source and direct_memories_source within the same scope
    Then child MemoryRevision snapshots accumulate sequentially under the same parent Memory resource

  Scenario: Resolving contradictory facts via provenance trust hierarchy
    Given an implicit conversational inference placing user in "Chicago"
    When CRM bootstrapped data confirms "Austin" and explicit user input aligns with "Austin"
    Then higher-trust bootstrapped lineage overrides lower-trust implicit inference
    And tool_output sources are rejected from long-term memory persistence by default

  Scenario: Selective source revocation regenerates consolidated memories from surviving sources
    Given a consolidated Memory blended from "src-crm" (tier high) and "src-chat-1" (fact "window seat + vegetarian meal")
    When "src-crm" is revoked via revoke_source
    Then the Memory is NOT blindly deleted
    And it is regenerated solely from "src-chat-1" with a new MemoryRevision recording surviving lineage

  Scenario: Corroboration via revisions_per_candidate_count and dynamic time-decay confidence
    Given two candidates: one repeated across 3 trusted revisions under revisions_per_candidate_count=10 and one uncorroborated outlier
    When scoring dynamic confidence at inference time and building the system prompt
    Then the corroborated memory receives higher confidence than the uncorroborated memory
    And confidence decreases as age grows while staying injected in system prompt context rather than user reply

  Scenario: Active pruning removes low-confidence and time-decayed memories
    Given an aged low-trust implicit memory and a fresh trusted corroborated memory
    When prune_low_confidence runs after elapsed decay duration
    Then only the decayed low-confidence memory is pruned while the corroborated memory survives
```
