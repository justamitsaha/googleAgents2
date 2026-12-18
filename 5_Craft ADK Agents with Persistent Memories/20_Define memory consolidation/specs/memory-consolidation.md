# Spec: Memory Consolidation Engine

## 1. Background ("Why")

Simply appending extracted facts to a vector store causes persistent memory to degrade rapidly: paraphrases create clutter ("flight to NYC" vs. "trip to New York"), contradictions coexist ("window seat" vs. "aisle seat"), coarse goals fail to evolve cleanly, and expired context lingers past its useful lifetime.

Memory consolidation solves these four failure modes via deterministic transaction rules:
- **Canonical candidate merging & conflict resolution:** Step 1 selects semantically equivalent candidates; Step 2 evaluates duplication, evolution, or invalidation (`ADD`, `UPDATE`, `DELETE`); Step 3 writes atomic updates plus provenance `TransactionLogEntry` records.
- **Metadata isolation via `metadata_merge_strategy`:** Supporting `MERGE`, `OVERWRITE`, and `REQUIRE_EXACT_MATCH` lets multi-tenant or multi-channel memories govern whether updates combine attributes, replace tags, or isolate records whose metadata differs.
- **Scoped per-request extraction (`allowed_topics`) & decay (`PRUNE_TTL`):** Restricting topics per call and deterministically pruning records past `expires_at` before retrieval/consolidation keeps memory stores lean and trustworthy.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `time`, `uuid`, `json`, `unittest`)
- **Valid `metadata_merge_strategy` Values:** `{"MERGE", "OVERWRITE", "REQUIRE_EXACT_MATCH"}` (default `"MERGE"`)
- **Topic Override Keys (`allowed_topics`):** `managed_memory_topic` and `custom_memory_topic_label`

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `ConsolidatedRecord` | Stored canonical memory | Stores `memory_id`, `user_id`, `semantic_key`, `topic`, `content`, typed `metadata`, timestamps, `expires_at` |
| `TransactionLogEntry` | Provenance audit trail | Records `operation` (`ADD`, `UPDATE`, `DELETE`, `PRUNE_TTL`), `reason`, `previous_content`, `new_content`, `timestamp` |
| `_merge_metadata()` | Strategy-driven metadata resolver | Applies `MERGE` (union with incoming precedence), `OVERWRITE` (replace dict), or `REQUIRE_EXACT_MATCH`; raises `ValueError` on unknown strategy |
| `ConsolidationEngine` | 3-step transactional engine | `generate()` prunes expired records -> resolves `allowed_topics` -> selects candidates -> commits `ADD` / `UPDATE` / `DELETE`; `retrieve_active()` returns non-expired records |

**Consolidation Rules:**
1. Under `REQUIRE_EXACT_MATCH`, only candidates where `candidate.metadata == incoming_meta` match; mismatches leave existing candidates intact and emit `ADD`.
2. Any stored record where `now >= expires_at` is deleted before candidate selection or active retrieval, logging `PRUNE_TTL`.
3. Passing `allowed_topics` limits extraction strictly to the listed `managed_memory_topic` and `custom_memory_topic_label` values for that call.

## 5. Gherkin Scenarios

```gherkin
Feature: Memory Consolidation, Metadata Merge Strategies, and Topic Restriction

  Scenario: Deduplicating paraphrased facts into one consolidated memory
    Given an empty Memory Bank for user "u1"
    When events generate "I need a flight to NYC" and later "I'm planning a trip to New York"
    Then candidate selection links the semantic NYC/New York concepts
    And only one consolidated travel destination memory exists in the store

  Scenario: Resolving conflicts and evolving nuances across updates
    Given user "u1" previously stored an interest in general marketing
    When a new event states "Actually leading the Q4 marketing launch project"
    Then consolidation executes UPDATE on the existing marketing candidate preserving provenance
    When a contradictory update supersedes seat or preference state
    Then conflicting state is replaced rather than stored alongside old contradictions

  Scenario: Enforcing MERGE, OVERWRITE, and REQUIRE_EXACT_MATCH metadata strategies
    Given an existing memory carrying metadata {"env": {"string_value": "prod"}, "owner": {"string_value": "sales"}}
    When updated under "MERGE" with {"reviewed": {"bool_value": True}}
    Then metadata retains "env", "owner", and "reviewed"
    When updated under "OVERWRITE" with {"tier": {"string_value": "gold"}}
    Then metadata contains ONLY {"tier": {"string_value": "gold"}}
    When updated under "REQUIRE_EXACT_MATCH" with non-matching metadata {"tier": {"string_value": "silver"}}
    Then the original memory stays untouched and a separate memory is created

  Scenario: Restricting extraction with per-request allowed_topics
    Given input containing personal info, travel destination, and custom business_feedback
    When generate is called with allowed_topics=[USER_PERSONAL_INFO, custom "business_feedback"]
    Then ONLY personal info and business_feedback memories are extracted while travel destination is skipped

  Scenario: Pruning decayed memories past TTL expiration
    Given a consolidated memory created at t=100 with TTL=500s
    When candidate selection runs at t=700
    Then expired entries are pruned and excluded from active retrieval and transactions
```
