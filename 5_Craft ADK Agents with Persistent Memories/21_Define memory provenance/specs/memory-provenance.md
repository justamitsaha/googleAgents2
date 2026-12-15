# Spec: Memory Provenance, Revisions, Selective Revocation, and Confidence Scoring

## Architecture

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

## Scenarios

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
