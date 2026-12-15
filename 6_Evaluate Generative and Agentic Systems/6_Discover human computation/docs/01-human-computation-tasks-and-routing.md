# Human Computation: Task Types, Annotators & Work Routing

## 1. Systematic Human Computation vs Vibes vs HITL
- **Vibe testing** *(fails in production)*: Subjective, non-reproducible, blind to prompt-change regressions.
- **Human computation**: Structured offline evaluation & dataset creation governed by guidelines, standardized formats, and statistical agreement checks.
- **vs HITL**: HITL intervenes inside **live runtime runs**; human computation evaluates & curates datasets **offline**.

## 2. Generation vs Rating Tasks
- **Generation tasks**: Humans create target data (*golden dataset*, *golden label*, *validation set*, *ground truth*), including ideal tool calls, parameters, and multi-step reasoning trajectories.
- **Rating tasks** *(5 primary formats)*:
  1. **Rating & absolute scoring**: Numeric Likert (`1–5`) or binary thumbs up/down.
  2. **Relative comparison (SxS)**: Side-by-side ranking of two outputs.
  3. **Error categorization & span highlighting**: Tagging spans *(e.g., unsupported hallucination)*.
  4. **Critique & open-ended feedback**: Qualitative written explanation.
  5. **Correction & post-editing**: Editing drafts directly -> measures correction rate while bootstrapping golden labels.

## 3. Annotator Selection & Routing
- **SMEs** *(doctors, lawyers, engineers)*: Mandatory for specialized high-risk domains; expensive & scarce.
- **General annotators**: Cost-effective scale for tone, formatting, and baseline checks.
- **Quality controls**: Prefer **duplicate work** (multiple raters per item to measure agreement & refine rubrics) over single-rater labeling, alongside **peer auditing**; cap sessions at **< 1 hour** to prevent fatigue.
