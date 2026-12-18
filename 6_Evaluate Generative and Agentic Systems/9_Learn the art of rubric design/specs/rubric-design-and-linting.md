# Spec: Rubric Linting, Operational Refinement, and Severity-Weighted Agreement

## 1. Background ("Why")

LLM-as-a-judge autoraters and human evaluation teams are only as reliable as the **evaluation rubrics** that instruct them. When teams grade generative or agentic outputs using subjective impressions (*"sounds professional"*, *"good length"*, *"seems basically correct"*), independent raters and automated judges interpret criteria differently, producing noisy, irreproducible scores.

Equally damaging are structural rubric flaws that hide behind superficially plausible metrics:

- **Binary pass/fail scales** collapse minor formatting slips together with severe factual hallucinations, destroying signal for model comparison.
- **Criterion munging** (combining orthogonal traits such as *"Conciseness and relevance"*) and **criterion bleed** (duplicating *"factually accurate"* inside *"Completeness"*) double-penalize single failures and obscure which failure mode actually occurred.
- **Missing concrete anchors** leave boundary tiers (`1`, `3`, `5`) abstract, causing score drift across annotators.
- **Delegating initial rubric authoring** to generic crowdsourced pools or validating a rubric using its own authors introduces blind spots and confirmation bias.
- **Raw percent agreement** treats a harmless `4`-vs-`5` difference identically to a catastrophic `1`-vs-`5` disagreement, while heavy middle-score concentration and rater leniency/harshness biases mask broken rubrics.

Encoding rubric linting, SME ownership checks, naive-annotator independence, and **Quadratic Weighted Kappa (QWK)** deterministically in Python ensures bad rubrics are caught *before* scaling annotation or trusting autorater scores.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Draft["1. Pilot Rubric Draft (SME + Dev + PM)"] --> Lint["Static Rubric Linter (Binary / Vague / Missing Anchors / Munging / Overlap)"]
    Lint -->|Issues Found| Fix["5. Rewrite Criteria & Add Anchors"] --> Draft
    Lint -->|Clean Spec| Naive["2. Naive Expert Test Batch"]
    Naive --> Diag["3. Severity & Bias Analyzer (Quadratic Kappa + Rater Bias + Prevalence)"]
    Diag -->|Low QWK| Fix
    Diag -->|High QWK| Scale["4. Approved for Scale Annotation"]
```

---

## 3. Pinned Versions & Dependencies

This lesson's offline reference implementation uses Python's standard library so all unit tests and demo runs execute deterministically with zero external network calls or API credentials.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `collections.Counter`, `dataclasses`, `json`, `unittest`, and PEP 604 union syntax `str | None`).
- **External Runtime Dependencies:** None (offline standard-library toolkit).
- **Course Ecosystem Alignment (for live ADK / `agents-cli` projects):** `google-adk` (ADK 2.0 conventions) and `google-agents-cli` (`agents-cli eval run`, `eval_config.yaml`, `rubric_groups`, and `final_response_quality` / custom LLM-judge metrics).

---

## 4. Technical Design

### 4.1 Data Contracts (`rubric_studio.py`)

- `ScaleLevel(score: int, label: str, definition: str, anchor_example: str | None = None)` (frozen dataclass): Represents one tier on a criterion scale alongside its operational definition and optional concrete transcript anchor.
- `RubricDimension(name: str, levels: tuple[ScaleLevel, ...])` (frozen dataclass): Represents a single atomic quality dimension and its graduated scale levels.
- `RubricSpec(rubric_id: str, authors: tuple[str, ...], created_by_sme_or_pm: bool, dimensions: tuple[RubricDimension, ...])` (frozen dataclass): Captures the full rubric plus author provenance and SME/PM ownership flag.
- `LintFinding(code: str, dimension: str, detail: str)` (frozen dataclass): Structured anti-pattern finding emitted by `lint_rubric`.

### 4.2 Static Rubric Linter (`lint_rubric(rubric: RubricSpec) -> list[LintFinding]`)

Audits a `RubricSpec` against operationalization and anti-pattern rules:

1. **SME/PM Ownership:** If `not rubric.created_by_sme_or_pm`, emits `code="delegated_to_non_sme"` on `dimension="rubric_metadata"`.
2. **Graduated Scale Check:** If `len(dim.levels) < 3`, emits `code="binary_scale_too_rigid"`.
3. **Criterion Munging Check:** If `" and "` appears in `dim.name.lower()` (excluding `"factual accuracy and groundedness"`), emits `code="criterion_munging"`.
4. **Concrete Anchor Check:** If any `ScaleLevel` in `dim.levels` has a missing or whitespace-only `anchor_example`, emits `code="missing_concrete_anchors"`.
5. **Vague Subjective Wording Check:** Scans concatenated lowercased level definitions against `VAGUE_PHRASES` (`"seems basically"`, `"good length"`, `"flows nicely"`, `"sounds like a robot"`, `"sounds professional"`, `"high quality"`, `"too long or wordy"`, `"too short or too long"`, `"outside information"`, `"significant"`, `"minor error"`, `"more comprehensive"`, `"strongly agree"`) and emits `code="vague_subjective_wording"` per matched phrase.
6. **Cross-Criterion Duplication Check:** If another dimension starts with `"factual"` and the current dimension's definitions contain `"factually accurate"`, emits `code="cross_criterion_duplication"`.

### 4.3 Severity-Weighted Agreement & Bias Diagnostics (`quadratic_weighted_kappa`, `SeverityAwareAgreementAnalyzer`)

- `quadratic_weighted_kappa(ratings_a, ratings_b, *, min_score=1, max_score=5) -> float`:
  - Raises `ValueError` if `ratings_a` and `ratings_b` are empty or have unequal lengths.
  - Uses quadratic disagreement weight `((r - c) / span) ** 2` where `span = max(1, max_score - min_score)`—on a `1..5` scale, a `1`-vs-`5` mismatch (`16`) is penalized 16x more heavily than a `4`-vs-`5` mismatch (`1`).
  - Returns `round(1.0 - (num / den), 4)` (or `1.0` when `den == 0.0` and `num == 0.0`, else `0.0`).
- `SeverityAwareAgreementAnalyzer.analyze(*, rubric, rater_scores, min_score=1, max_score=5) -> dict[str, Any]`:
  - Raises `ValueError` if fewer than 2 raters are provided, if any rater in `rater_scores` appears in `rubric.authors` (enforcing naive-annotator independence), or if the first two raters' score lists are empty or unequal in length.
  - Computes and returns:
    - `raw_percent_agreement`: exact-match fraction rounded to 4 decimals.
    - `quadratic_weighted_kappa`: QWK across the first two raters.
    - `mean_score_by_rater`: per-rater mean score rounded to 3 decimals.
    - `rater_lenient_harsh_spread`: `max(mean) - min(mean)` rounded to 3 decimals.
    - `middle_rating_commonality`: fraction of all scores equal to `(min_score + max_score) // 2`.

### 4.4 Five-Step Iteration Loop (`run_rubric_iteration_step` & `rubric_design_demo.py`)

- `run_rubric_iteration_step(*, rubric, rater_scores, min_qwk=0.75) -> dict[str, Any]`:
  - Runs `lint_rubric(rubric)` and `SeverityAwareAgreementAnalyzer().analyze(rubric=rubric, rater_scores=rater_scores)`.
  - Approves scaling (`scale_approved=True`, `next_step="step_4_scale_up_annotation"`) **only if** `lint_issue_count == 0` **and** `quadratic_weighted_kappa >= min_qwk`; otherwise routes to `scale_approved=False`, `next_step="step_5_refine_rubric_and_retest"`.
- `rubric_design_demo.py`:
  - Demonstrates the progression from `_build_lesson_bad_rubric()` -> `_build_intermediate_munged_rubric()` -> `_build_clean_operational_rubric()`, contrasts `4`-vs-`5` vs `1`-vs-`5` QWK at identical `60%` raw agreement, and runs `run_rubric_iteration_step` to approval.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Rubric Design Validation, Anti-Pattern Linting, and Iteration Loop

  Scenario: Static rubric linter flags binary scales, vague wording, missing anchors, munging, and duplication
    Given the lesson's naive binary rubric plus an intermediate munged rubric combining "Conciseness and relevance" and cross-bleeding "factually accurate" into "Completeness"
    When lint_rubric inspects both rubrics
    Then findings report "binary_scale_too_rigid", "vague_subjective_wording", "missing_concrete_anchors", "criterion_munging", and "cross_criterion_duplication"

  Scenario: Well-defined un-munged graduated rubric with concrete anchors passes zero-lint validation
    Given a rubric separating Factual Accuracy, Completeness, Conciseness, Relevance, and Empathy into 1/3/5 graduated scales with concrete transcript anchors
    When lint_rubric validates it
    Then zero lint issues are emitted

  Scenario: Enforcing SME ownership on pilot drafting and naive-annotator independence during calibration
    Given a rubric authored by "sme-alice"
    When calibrating agreement using "sme-alice" as a rater OR validating initial draft without SME/PM oversight
    Then ValueError blocks self-validation and non-expert initial delegation

  Scenario: Quadratic weighted agreement penalizes 1-vs-5 disagreements far more than 4-vs-5
    Given rater pair P_minor differing by (4 vs 5) on two items and rater pair P_severe differing by (1 vs 5) on two items with identical 60% percent agreement
    When SeverityAwareAgreementAnalyzer computes Quadratic Weighted Kappa
    Then P_minor achieves high QWK while P_severe collapses sharply
    And individual lenient/harsh rater means plus middle-score commonality are reported

  Scenario: Running the 5-step rubric iteration loop from low agreement to scale-up approval
    Given pilot round 1 failing QWK < 0.70 due to ambiguous rubric wording
    When rubric is refined and re-rated in pilot round 2 achieving QWK >= 0.75
    Then run_rubric_iteration_step approves transition to Step 4 full-scale annotation
```
