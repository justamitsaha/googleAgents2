# Spec: Adaptive Rubrics & Fixed Meta-Rubric Audit

## 1. Background ("Why")

Fixed rubrics excel when workflows are narrow, high-stakes, and require strict longitudinal comparability across releases. However, fixed criteria break down in two common agent-evaluation scenarios:

1. **Heterogeneous open-ended tasks:** A general-purpose assistant might write a seasonal haiku on one turn and debug a Python `asyncio` deadlock on the next. No static checklist captures both syllable constraints and lock-order root-cause diagnosis without collapsing into vague umbrella rules.
2. **Internal agent malfunction triage while hill climbing:** Even when an end-to-end task fails, global outcome metrics rarely reveal *which* internal tool call caused the failure. Dynamically generating context-aware rubrics per tool trace pinpoints underperforming components (such as `tax_calculator` vs. `order_lookup`).

Adaptive rubrics solve the flexibility gap by generating per-input or per-tool evaluation criteria, but introducing an LLM-generated rubric creates **three core risks** that cannot be policed reliably by the same generator model:

- **Lack of auditability:** Ephemeral per-query rubrics prevent iterative SME refinement and traditional inter-rater agreement testing.
- **Unpredictability and inconsistency:** A generator can emit rubrics with non-standard scales, single-criterion narrowness, bloated checklists, prompt-ignoring rules, or nonsensical filler (for example, `"good vibes"` or `"vibes match universe"`).
- **Misleading aggregate metrics:** Averaging adaptive scores across unrelated domains (such as `poetry` and `legal_brief`) masks domain-specific failures behind a single blended number.

To keep adaptive evaluation trustworthy, **deterministic guardrails sit outside the generator and judge**: a static `FixedMetaRubric` validates every generated rubric *before* any score is accepted, and `aggregate_scores` enforces **domain-stratified** and **per-tool** reporting while emitting explicit warnings if naive cross-domain blending is requested.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Input["Heterogeneous Input Query / Tool Trace"] --> Gen["Adaptive Rubric Generator<br/>Tailored Criteria + Standardized 1..5 Scale"]
    Gen --> Meta{"Fixed Meta-Rubric Auditor<br/>Intent Fit / Specificity / No Nonsense / Scale"}
    Meta -->|Fail| Reject["Reject / Regenerate Rubric"] --> Gen
    Meta -->|Pass| Score["Score Candidate Output or Tool Call"]
    Score --> Agg{"Aggregate Mode"}
    Agg -->|Naive Global Across Domains| Warn["Misleading Blend Warning"]
    Agg -->|Domain-Stratified / Per-Tool| Report["Actionable Component & Domain Report"]
```

---

## 3. Pinned Versions & Dependencies

| Component | Pinned Requirement | Notes |
|---|---|---|
| **Python** | `>=3.11` | Uses `from __future__ import annotations`, `X \| Y` union types, `dataclasses`, `collections`, `re`, `json`, `unittest` (stdlib only for offline verification). |
| **External Network / LLM APIs** | None (Offline) | Deterministic simulation runs completely offline without credentials. |
| **Production ADK / CLI Context (Conceptual Mapping)** | `google-agents-cli >=1.18.0`, `google-adk >=2.0.0` | In live `agents-cli eval` suites, per-case adaptive criteria map to `rubric_groups` on dataset cases graded by `final_response_quality` or a local judge metric. |

---

## 4. Technical Design

### 4.1 Strategy Selection Contract (`recommend_rubric_type`)
- Signature: `recommend_rubric_type(*, open_ended_variety: bool, strict_longitudinal_tracking: bool, internal_tool_triage: bool = False) -> str`
- Invariant: Returns `"adaptive_with_meta_rubric"` when `internal_tool_triage` is `True` OR (`open_ended_variety` is `True` and `strict_longitudinal_tracking` is `False`). Otherwise returns `"fixed"`.

### 4.2 Data Contracts (`adaptive_rubrics.py`)
- `AdaptiveCriterion(frozen=True)`:
  - `name: str`
  - `operational_rule: str`
  - `weight: float = 1.0`
- `GeneratedRubric(frozen=True)`:
  - `task_id: str`
  - `domain: str`
  - `prompt: str`
  - `criteria: tuple[AdaptiveCriterion, ...]`
  - `scale_min: int = 1`
  - `scale_max: int = 5`
- `ScoredAdaptiveEval(frozen=True)`:
  - `task_id: str`
  - `domain: str`
  - `score: float` (validated within `[rubric.scale_min, rubric.scale_max]`)
  - `component_name: str | None = None`

### 4.3 Fixed Meta-Rubric Guardrail (`FixedMetaRubric`)
`FixedMetaRubric.audit(rubric: GeneratedRubric) -> dict[str, Any]` returns `{"passed": bool, "failures": list[str]}` and enforces these deterministic invariants:
1. **Standardized scale:** `scale_min == 1` and `scale_max == 5`; otherwise appends `"non_standard_scale"`.
2. **Bounded criteria count (`2..5`):**
   - `len(criteria) < 2` appends `"too_narrow_criteria_count"`.
   - `len(criteria) > 5` appends `"too_broad_criteria_count"`.
3. **Zero vague or nonsensical phrases:** Scans lowercased `name` and `operational_rule` strings against `_NONSENSE_OR_BROAD_PHRASES` (`"be awesome"`, `"good vibes"`, `"high-quality output"`, `"follows directions"`, `"vibes match"`, `"universe"`, `"anything good"`). Each match appends `f"vague_or_nonsensical_criterion:{bad}"`.
4. **Domain & prompt intent alignment:** For domains with configured cue vocabularies (`poetry`, `code_debug`, `legal_brief`, `tool_call`):
   - If neither the rubric rules nor the prompt contain any domain cue token, appends `"missing_domain_alignment"`.
   - If the generated rubric rules contain zero domain cue tokens, appends `"rubric_ignores_prompt_intent"`.

### 4.4 Adaptive Generator (`AdaptiveRubricGenerator`)
- `generate_for_query(*, task_id: str, prompt: str, domain: str) -> GeneratedRubric`: Builds domain-specific two-criterion rubrics on a `1..5` scale for `"poetry"`, `"code_debug"`, `"legal_brief"`, or a general fallback (`Constraint Satisfaction`, `Factual Soundness`).
- `generate_for_tool_call(*, task_id: str, tool_name: str, user_goal: str) -> GeneratedRubric`: Builds a `"tool_call"` domain rubric grading `"Tool Selection & Parameter Accuracy"` and `"Downstream Output Handling"` tailored to `tool_name` and `user_goal`.

### 4.5 Pipeline Gating & Stratified Aggregation (`AdaptiveEvaluationPipeline`)
- `evaluate_with_rubric(*, rubric: GeneratedRubric, score: float, component_name: str | None = None) -> ScoredAdaptiveEval`:
  - Runs `self.meta_rubric.audit(rubric)`. Raises `ValueError` if `not audit["passed"]`.
  - Raises `ValueError` if `not (rubric.scale_min <= score <= rubric.scale_max)`.
  - Appends and returns `ScoredAdaptiveEval`.
- `aggregate_scores(*, stratify_by_domain: bool = True) -> dict[str, Any]`:
  - Empty state returns `{"by_domain": {}, "weakest_tools": [], "warnings": []}`.
  - Computes rounded (`3` decimal places) per-domain means (`by_domain`) and component tool means sorted ascending (`weakest_tools`) so the lowest-scoring tool is at index `0`.
  - When `stratify_by_domain=True`, returns `"mode": "stratified_by_domain"` with `warnings: []`.
  - When `stratify_by_domain=False`, returns `"mode": "naive_unstratified_global"` with `naive_global_mean` and appends a `"misleading_aggregation: ..."` warning whenever `len(by_domain) > 1`.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Adaptive Rubric Generation, Fixed Meta-Rubric Auditing, and Stratified Aggregation

  Scenario: Generating distinct tailored rubrics for poetry vs code debugging
    Given two sequential requests: "Write a haiku about autumn" and "Debug this Python async deadlock"
    When AdaptiveRubricGenerator generates rubrics for each input
    Then the poetry rubric enforces syllable structure and imagery while the code rubric enforces root-cause diagnosis and deadlock fix

  Scenario: Fixed Meta-Rubric rejects malformed, over-broad, too-narrow, or nonsensical generated rubrics
    Given a FixedMetaRubric requiring 2..5 criteria, prompt intent alignment, standardized 1..5 scale, and zero vague nonsense phrases
    When evaluating an adaptive rubric with nonsensical wording ("vibes match universe") or single-criterion narrowness
    Then FixedMetaRubric rejects the rubric with exact failure codes

  Scenario: Preventing misleading aggregate scores across incompatible domains (poetry vs legal briefs)
    Given scored runs spanning "poetry" (mean 4.8) and "legal_brief" (mean 2.1)
    When aggregate_scores runs in stratified mode vs naive unstratified mode
    Then stratified reporting surfaces distinct per-domain averages while unstratified blending emits a misleading_aggregation warning

  Scenario: Isolating failing internal agent tools during hill climbing
    Given multi-step tool execution traces covering "order_lookup" and "tax_calculator"
    When generating context-adapted per-tool rubrics and grading calls
    Then malfunction analysis pinpoints "tax_calculator" as the lowest-scoring component needing improvement

  Scenario: Choosing Fixed vs Adaptive+MetaRubric based on workflow variability
    Given a narrow compliance pipeline vs an open-ended general assistant and tool debugger
    When recommend_rubric_type evaluates scope variability and longitudinal tracking needs
    Then narrow compliance selects "fixed" while open-ended assistant and tool triage select "adaptive_with_meta_rubric"
```
