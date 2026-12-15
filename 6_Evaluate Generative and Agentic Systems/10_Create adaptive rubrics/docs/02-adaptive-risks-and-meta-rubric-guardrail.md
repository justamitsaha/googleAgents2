# Adaptive Rubric Risks & Fixed Meta-Rubric Guardrails

## 1. Three Core Risks
- **Lack of auditability**: Ephemeral per-query rubrics prevent iterative SME refinement and traditional human agreement testing.
- **Unpredictability & inconsistency**: Generator models can emit rubrics that are too narrow, too broad, or nonsensical.
- **Misleading aggregate metrics**: Combining adaptive scores across unrelated domains *(e.g., poetry vs legal briefs)* forces vague umbrella labels (*"follows directions"*) that mask domain-specific failures; full comparability restricts rubric flexibility.

## 2. Mitigation Strategy: The Fixed Meta-Rubric
- Evaluate the generated adaptive rubrics themselves using an unchanging **fixed meta-rubric** enforcing minimum specificity, prompt alignment, valid scale bounds, and zero nonsensical criteria before scoring model outputs.
- Pair meta-rubric gating with **domain-stratified reporting** rather than blind cross-task averaging.
