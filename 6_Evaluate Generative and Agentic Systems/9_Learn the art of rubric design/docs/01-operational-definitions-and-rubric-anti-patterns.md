# Operational Definitions & Rubric Design Anti-Patterns

## 1. Operationalizing Subjective Quality
- Convert subjective impressions (*"sounds professional"*, *"good length"*) into measurable behavioral criteria so five independent raters assign the exact same score *(e.g., no apology in sentence 1, uses active voice, fewer than 3 sentences with zero repeated facts)*.
- Balance three competing dimensions:
  - **Length**: Concise rubrics speed up grading but risk ambiguity; detailed rubrics stabilize scoring but slow annotators.
  - **Exhaustiveness**: Cover positive/negative cues without overwhelming raters with every rare edge case.
  - **Specificity**: Keep criteria unambiguous while retaining enough flexibility for valid unexpected variations.

## 2. Three Best Practices & Anti-Patterns Caught in Critique
- **Graduated scales over binary checkboxes**: Multi-level scales with dimension-specific labels stop minor typos from tying with dangerous hallucinations.
- **Separate, non-overlapping dimensions**:
  - Avoid **criterion munging** *(never combine `Conciseness` and `Relevance` into one score—concise outputs can be off-topic, and relevant ones wordy)*.
  - Avoid **criterion bleed** *(do not repeat `factually accurate` inside `Completeness`)*.
  - Eliminate undefined qualifiers (*"outside information"*, *"significant vs minor error"*, *"comprehensive"*).
- **Concrete reference anchors**: Pair rating levels (`1`, `3`, `5`) with sample transcripts illustrating what belongs in each tier.
