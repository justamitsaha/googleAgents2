# Lineage Curation, Confidence Decay & Inference Prompting

## 1. Operational Curation Challenges
- **Conflict resolution**: Resolve contradictions using trust hierarchy (e.g., bootstrapped/explicit > implicit > tool output), recency, and multi-source corroboration.
- **Selective revocation on data removal**: Rather than deleting every memory touched by a revoked source, **regenerate** affected memories using only remaining valid sources.
- **Corroboration depth (`revisions_per_candidate_count`)**: Controls how many prior revisions Memory Bank inspects during consolidation (e.g., `10`) to distinguish repeated trends from one-time outliers—higher depth increases consolidation token cost.

## 2. Dynamic Confidence & Inference Pruning
- **Active pruning targets**: Time-decayed stale facts, uncorroborated weak inferences, and trivial facts misaligned with current user goals.
- **Inference injection**: Dynamic confidence rises with trusted corroboration and falls with age or contradictions; pass curated facts **plus confidence scores** into the LLM's system prompt rather than showing raw scores to users.
