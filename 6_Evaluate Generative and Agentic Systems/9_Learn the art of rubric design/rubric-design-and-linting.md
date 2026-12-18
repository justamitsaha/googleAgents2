# The Art of Rubric Design

## Purpose of This Document

When teams evaluate generative and agentic systems—whether with human reviewers or LLM-as-a-judge autoraters—their scores are only as trustworthy as the **evaluation rubric** behind them. If two annotators (or two judge runs) read *"sounds professional"* or *"good length"* differently, your evaluation metrics measure rater randomness rather than agent quality.

**The purpose of this document** is to give you a clear, self-contained conceptual foundation for designing unambiguous, calibrated evaluation rubrics. Rather than jumping straight into helper functions, it explains *why* subjective rubrics fail, *how* to eliminate structural anti-patterns before collecting labels, *why* raw percent agreement hides severe scoring errors, and *how* those ideas map directly to the offline toolkit in this lesson folder.

## What This Document Covers

1. **Operationalizing Subjective Quality**: Turning vague impressions into observable behavioral rules while balancing length, exhaustiveness, and specificity.
2. **Three Best Practices & Common Rubric Anti-Patterns**: Avoiding binary scales, criterion munging, criterion bleed, undefined qualifiers, and anchor-free tiers.
3. **The Five-Step Rubric Iteration Loop**: Why SMEs, developers, and PMs must co-author the pilot rubric before scaling annotation.
4. **Measuring Agreement Beyond Percent Agreement**: Enforcing naive-annotator independence and diagnosing disagreement severity (Quadratic Weighted Kappa), rater leniency/harshness bias, and middle-score commonality.
5. **Architecture & End-to-End Walkthrough**: How the concepts map directly to [`specs/rubric-design-and-linting.md`](specs/rubric-design-and-linting.md), [`rubric_studio.py`](rubric_studio.py), [`rubric_design_demo.py`](rubric_design_demo.py), and [`tests/test_rubric_studio.py`](tests/test_rubric_studio.py).
6. **Local Verification & Applying These Principles From Scratch**: Running the offline test suite and demo, plus a step-by-step checklist for adopting calibrated rubrics in any new project.

---

## 1. Operationalizing Subjective Quality

### Turning Impressions into Observable Rules

Human reviewers naturally describe quality using holistic impressions such as *"sounds professional"*, *"good length"*, or *"seems basically correct"*. The problem is that two conscientious people will interpret *"professional"* or *"good length"* in completely different ways.

**Operationalization** converts a subjective impression into measurable, observable behavioral criteria so five independent raters assign the exact same score to the same transcript. For example, instead of asking whether a support reply *"sounds professional and concise"*, an operational definition specifies:

- Zero apologies in sentence 1.
- Active voice throughout.
- Fewer than 3 sentences (`<= 2` sentences for top tier) with zero repeated facts.

When every tier is anchored to observable evidence in the response, both human raters and LLM judges stop guessing what the rubric author intended.

### Balancing Three Competing Dimensions

Writing a rubric always involves trade-offs across three competing pressures:

| Dimension | Too Little | Too Much | Target Balance |
|---|---|---|---|
| **Length** | Ultra-short rubrics speed up grading but leave gray areas that cause rater drift. | Exhaustive manuals stabilize scoring but slow annotators down and fatigue LLM judges. | Concise per-level rules that highlight the exact deciding cues. |
| **Exhaustiveness** | Missing common failure modes causes raters to improvise ad-hoc penalties. | Trying to enumerate every rare edge case overwhelms raters and bloats prompts. | Cover the primary positive and negative cues; refine rare edge cases during pilot iterations. |
| **Specificity** | Vague adjectives (*"comprehensive"*, *"significant"*) invite subjective interpretation. | Overly rigid formatting rules penalize valid, unexpected phrasings. | Observable behavioral criteria that leave room for legitimate variation. |

---

## 2. Three Best Practices & Anti-Patterns Caught in Critique

Before collecting a single batch of human annotations—or wiring a rubric into `agents-cli eval` (`rubric_groups` or `final_response_quality` configs)—audit the draft for three structural best practices and their corresponding anti-patterns.

### 2.1 Graduated Scales Over Binary Checkboxes

- **The anti-pattern (`binary_scale_too_rigid`):** Grading complex dimensions on a `0 / 1` pass/fail checkbox.
- **Why it fails:** A binary scale forces a minor stylistic typo into the exact same failure bucket (`0`) as a dangerous policy hallucination. You lose all sensitivity to partial progress when comparing candidate prompts or models.
- **The fix:** Use a **graduated scale** (`>= 3` levels, typically `1 / 3 / 5`) with dimension-specific labels (for example, `1 = Fabricated`, `3 = Partially grounded`, `5 = Strictly grounded`).

### 2.2 Separate, Non-Overlapping Dimensions

Each rubric dimension should measure **one atomic quality trait** so failures stay diagnosable:

- **Avoid criterion munging (`criterion_munging`):** Never bundle two orthogonal traits into one score—such as *"Conciseness and relevance"* or *"Length and style"*. An output can be terse yet completely off-topic, or highly relevant yet overly wordy; a single score cannot tell engineers which problem to fix.
- **Avoid criterion bleed (`cross_criterion_duplication`):** Never repeat one dimension's rule inside another—such as checking *"factually accurate"* inside `Completeness`. If a hallucinated answer gets penalized under both `Factual groundedness` and `Completeness`, one error is double-counted and your failure diagnostics break down.
- **Eliminate undefined qualifiers (`vague_subjective_wording`):** Strip out phrases like *"outside information"*, *"significant vs minor error"*, *"more comprehensive"*, *"flows nicely"*, *"sounds like a robot"*, or *"good length"*. Replace each qualifier with concrete thresholds or observable markers.

### 2.3 Concrete Reference Anchors

- **The anti-pattern (`missing_concrete_anchors`):** Defining score levels purely in abstract prose.
- **Why it fails:** Even well-written rules leave boundary ambiguity—especially at the middle tier (`3`).
- **The fix:** Pair every rating level (`1`, `3`, `5`) with a **concrete reference transcript** showing what belongs in that tier (for instance, `'30-day return per Policy §2 with original receipt.'` for tier `5` vs `'30-day return applies; carrier picks up Fridays'` for tier `3`).

---

## 3. The Five-Step Rubric Iteration Loop (SME / Dev / PM Led)

Never delegate initial rubric authoring to generic crowdsourced annotator pools. Generic pools lack product context, miss subtle policy failures, and cannot resolve architectural ambiguities. Instead, keep initial design and calibration inside a tight **SME + Developer + PM** loop:

1. **Step 1 — Draft pilot rubric:** SMEs, developers, and PMs write operational criteria tied directly to system goals and failure modes.
2. **Step 2 — Expert annotation:** A small group of independent SMEs/naive raters grades a small sample batch (typically a few hours of work) using the pilot rubric.
3. **Step 3 — Analyze disagreements:** Inspect where raters diverged and compute severity-weighted agreement.
   - If agreement meets the target threshold (`QWK >= min_qwk`, e.g., `0.75`) with zero structural lint issues -> advance to **Step 4**.
   - If agreement is low or lint issues exist -> route to **Step 5**.
4. **Step 4 — Scale up annotation:** Approve the calibrated rubric and expand annotation across the full evaluation dataset (or deploy it as an autorater rubric).
5. **Step 5 — Refine rubric:** Rewrite vague rules, split munged dimensions, add clarifying transcript anchors, and loop back to **Step 2** on a fresh validation pass.

---

## 4. Validating Agreement Beyond Percent Agreement

### Always Test With Naive Annotators

If the same SME who authored the rubric also grades the calibration batch, hidden ambiguities go unnoticed because the author reads their own mental intent into vague wording. Agreement calibration must enforce **naive-annotator independence**: raters in the validation batch must be disjoint from `rubric.authors`.

### Why Raw Percent Agreement Misleads

Suppose two rater pairs both achieve **60% raw percent agreement** (agreeing on 3 out of 5 items):

- Pair `P_minor` disagrees by `4 vs 5` on the remaining two items.
- Pair `P_severe` disagrees by `1 vs 5` on the remaining two items.

Raw percent agreement declares both pairs equally reliable (`0.60`), hiding a catastrophic breakdown in `P_severe`. Three diagnostics expose what raw percentage hides:

1. **Disagreement severity (Quadratic Weighted Kappa — QWK):**
   QWK weights disagreements by the square of their distance across the scale span `((r - c) / span) ** 2`. On a `1..5` scale (`span = 4`), a `1`-vs-`5` mismatch receives a weight of `(4/4)^2 = 1.0`, whereas a `4`-vs-`5` mismatch receives `(1/4)^2 = 0.0625`—penalizing severe flips **16x more heavily**. In the lesson's demo, `P_minor` achieves `QWK = 0.9107` while `P_severe` collapses to `0.0` at the exact same `60%` raw agreement.
2. **Individual annotator biases:**
   Comparing per-rater mean scores (`rater_lenient_harsh_spread`) reveals whether one annotator consistently scores harshly (e.g., mean `1.5`) while another scores leniently (e.g., mean `4.75`), indicating misaligned tier expectations or uncalibrated training.
3. **Rating commonality (prevalence):**
   If most items cluster in the middle score (e.g., `3` on a `1..5` scale), raters match frequently by chance. Tracking `middle_rating_commonality` flags inflated raw percent agreement caused by central-tendency bias.

In live **`agents-cli eval`** workflows, calibrated rubrics feed directly into custom judge prompts or per-case `rubric_groups` in `eval_config.yaml`, ensuring automated LLM judges enforce the exact same non-overlapping, anchored standards across every evaluation run.

---

## 5. Architecture & End-to-End Walkthrough

The lesson's offline reference implementation mirrors the five-step loop deterministically in Python with zero network calls:

```mermaid
flowchart TB
    Draft["1. Pilot Rubric Draft (RubricSpec: SME + Dev + PM)"] --> Lint["lint_rubric(): Binary / Vague / Missing Anchors / Munging / Overlap"]
    Lint -->|Issues Found| Fix["5. Rewrite Criteria & Add Anchors"] --> Draft
    Lint -->|Clean Spec| Naive["2. Naive Expert Test Batch (Disjoint from authors)"]
    Naive --> Diag["3. SeverityAwareAgreementAnalyzer (QWK + Rater Bias + Middle Prevalence)"]
    Diag -->|QWK < min_qwk| Fix
    Diag -->|QWK >= min_qwk| Scale["4. step_4_scale_up_annotation"]
```

### Lesson Files & Responsibilities

- **[`specs/rubric-design-and-linting.md`](specs/rubric-design-and-linting.md)**: The single source of truth specifying the background rationale, Mermaid workflow, pinned runtime dependencies, Python contracts, and 5 Gherkin acceptance scenarios.
- **[`rubric_studio.py`](rubric_studio.py)**:
  - Data models: `ScaleLevel`, `RubricDimension`, `RubricSpec`, and `LintFinding`.
  - `lint_rubric()`: Audits SME/PM ownership (`delegated_to_non_sme`), scale granularity (`binary_scale_too_rigid`), composite names (`criterion_munging`), missing examples (`missing_concrete_anchors`), unoperationalized wording in `VAGUE_PHRASES` (`vague_subjective_wording`), and duplicated factual checks (`cross_criterion_duplication`).
  - `quadratic_weighted_kappa()` & `SeverityAwareAgreementAnalyzer`: Enforces naive-annotator independence (raising `ValueError` if any rater is in `rubric.authors`) and computes `raw_percent_agreement`, `quadratic_weighted_kappa`, `mean_score_by_rater`, `rater_lenient_harsh_spread`, and `middle_rating_commonality`.
  - `run_rubric_iteration_step()`: Gates progression to `step_4_scale_up_annotation` on zero lint findings and `quadratic_weighted_kappa >= min_qwk` (default `0.75`).
- **[`rubric_design_demo.py`](rubric_design_demo.py)**: Walks through `_build_lesson_bad_rubric()` -> `_build_intermediate_munged_rubric()` -> `_build_clean_operational_rubric()`, contrasts `4`-vs-`5` (`0.9107` QWK) against `1`-vs-`5` (`0.0` QWK) at `60%` raw agreement, and runs `run_rubric_iteration_step()` to scale-up approval.
- **[`tests/test_rubric_studio.py`](tests/test_rubric_studio.py)**: Offline `unittest` suite mapping 1-to-1 to the spec's Gherkin scenarios plus demo execution:

| Gherkin Scenario / Check | Test Method in [`tests/test_rubric_studio.py`](tests/test_rubric_studio.py) |
|---|---|
| Static linter flags binary scales, vague wording, missing anchors, munging, duplication | `test_scenario_static_linter_flags_anti_patterns` |
| Clean graduated rubric with concrete anchors passes zero-lint | `test_scenario_clean_graduated_rubric_passes_zero_lint` |
| SME ownership & naive-annotator independence enforcement | `test_scenario_enforces_sme_ownership_and_naive_annotators` |
| QWK penalizes `1`-vs-`5` far more than `4`-vs-`5` + bias/prevalence diagnostics | `test_scenario_quadratic_kappa_penalizes_1_vs_5_far_more_than_4_vs_5` |
| 5-step iteration loop from low QWK to Step 4 scale-up approval | `test_scenario_five_step_rubric_iteration_loop` |
| Offline walkthrough demo executes cleanly | `test_demo_runs_cleanly` |

---

## 6. Local Verification

Run both commands from inside this lesson directory (`6_Evaluate Generative and Agentic Systems/9_Learn the art of rubric design`) with no API keys or internet access required:

```powershell
python -m unittest discover -s tests -v
python rubric_design_demo.py
```

- `unittest` verifies all 5 Gherkin scenario contracts plus the demo summary assertions.
- `rubric_design_demo.py` prints a JSON report showing lint codes shrinking from `bad-binary-v0` and `intermediate-v1` down to `0` findings on `operational-v2`, alongside the `4`-vs-`5` vs `1`-vs-`5` QWK comparison and `step_4_scale_up_annotation` approval.

---

## 7. Applying These Principles From Scratch in Any New Project

Follow this checklist whenever designing human or LLM-judge rubrics for a new agent or generative application:

1. **Assemble SME + Dev + PM owners:** Never outsource initial rubric authoring to a generic annotation pool. List the top failure modes observed in real or pilot traces first.
2. **Split quality into orthogonal dimensions:** Give each dimension one atomic concern (e.g., `Factual groundedness`, `Completeness`, `Conciseness`). Reject any dimension containing `"and"` unless strictly proven inseparable, and strip cross-dimension duplicates.
3. **Define graduated `1 / 3 / 5` tiers with observable rules:** Replace subjective adjectives (*"good"*, *"significant"*, *"professional"*) with concrete counts, policy citations, or explicit structural cues.
4. **Attach a concrete transcript anchor to every tier:** Include at least one realistic sample response per score level (`1`, `3`, `5`) so raters calibrate on examples rather than definitions alone.
5. **Lint before labeling:** Run an automated pre-flight check (like `lint_rubric()`) in CI or pre-annotation scripts to block binary scales, missing anchors, and vague wording early.
6. **Calibrate with naive annotators using QWK:** Have at least two raters who *did not* write the rubric score a small pilot batch independently. Require `QWK >= 0.75`, inspect per-rater mean spreads for leniency/harshness bias, and check middle-score concentration before scaling up or deploying the rubric to an autorater.
