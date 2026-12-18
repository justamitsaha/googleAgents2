# Spec: Human Computation & Inter-Annotator Agreement

## 1. Background ("Why")

Evaluating generative and agentic systems through ad-hoc "vibe testing" is subjective, non-reproducible, and blind to subtle regressions whenever prompts, tools, or models change. At the same time, **human computation** is distinct from **Human-in-the-Loop (HITL)**: HITL intervenes inside *live runtime* agent executions, whereas human computation conducts structured *offline* dataset curation and evaluation governed by explicit guidelines, standardized task formats, and statistical agreement checks.

Without deterministic guardrails around how human feedback is collected and verified, teams fall into predictable traps:
- **Expertise & fatigue errors:** Routing high-risk domain tasks (medical, legal, engineering) to non-expert annotators or running sessions beyond `60` minutes produces noisy labels.
- **Relative comparison blind spots:** Side-by-side (SxS) preference wins even when *both* candidate outputs fail the minimum quality bar, and SxS ties emit zero quality signal without an absolute rubric.
- **The skewed-prevalence trap:** Raw percent agreement looks artificially high when one class dominates (e.g., 95% `"pass"`), masking total disagreement on minority failure cases.
- **Uncalibrated autoraters:** LLM-as-a-judge autoraters drift from human standards unless continuously audited against a human consensus golden set using chance-corrected agreement.

This specification defines deterministic routing controls, post-edit golden dataset bootstrapping, SxS-vs-absolute diagnostics, inter-rater reliability (IRR) metrics (`cohens_kappa`, `krippendorffs_alpha`), and autorater calibration gates.

## 2. Visual Architecture

```mermaid
flowchart TB
    Task["Evaluation Need"] --> Route["Annotator Router\nSME vs General + Session <= 60m + Duplicate Work"]
    Route -->|Generation / Post-Edit| Gold[("Golden Dataset\n& Tool Trajectories")]
    Route -->|Rating: Absolute / SxS / Spans| Raw["Collected Rater Matrix"]
    Raw --> IRR{"Agreement Check\nCohen's Kappa / Krippendorff's Alpha"}
    IRR -->|Low Agreement| FixRubric["Refine Guidelines & Rubric"] --> Route
    IRR -->|High Agreement| Consensus["Human Consensus Baseline"]
    Consensus --> Gate["Pre-Launch Gateway"]
    Consensus --> Cal["Calibrate & Audit Autorater"]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library only: `collections.Counter`, `dataclasses`, `json`, `pathlib`, `typing`, `unittest`)
- **Offline Execution:** Zero external packages, network calls, or live LLM credentials required
- **Default Governance Thresholds:**
  - `AnnotatorScheduler.MAX_SESSION_MINUTES = 60` (`1..60` minute valid session range)
  - `evaluate_sxs_vs_absolute(..., min_acceptable_score=4)`
  - `calibrate_autorater(..., min_kappa=0.70)`
  - Krippendorff's Alpha rubric gate in Gherkin acceptance scenarios: `< 0.67` triggers rubric revision, `>= 0.80` confirms aligned ratings

## 4. Technical Design

| Component | Role | Contract & Invariants |
| :--- | :--- | :--- |
| `AnnotatorProfile` | Immutable annotator descriptor | Frozen dataclass with `annotator_id: str`, `is_sme: bool`, `domain: str = "general"` |
| `TaskAssignment` | Immutable routing output | Frozen dataclass capturing `task_id`, `domain_risk`, `assigned_annotators: tuple[str, ...]`, `session_minutes`, `distribution_mode` |
| `AnnotatorScheduler.assign_task()` | Deterministic task router | Enforces `1 <= session_minutes <= 60` (`ValueError` otherwise), requires all `annotators` have `is_sme=True` when `domain_risk == "high"` (`PermissionError`), requires `len(annotators) >= 2` for `duplicate_work` (`ValueError`), and restricts `distribution_mode` to `("duplicate_work", "peer_audit")` (`ValueError`) |
| `PostEditSample` & `bootstrap_gold_from_post_edits()` | Correction metric & golden dataset builder | `was_corrected` compares `model_draft.strip() != edited_text.strip()`; returns `{"correction_rate": 0.0, "golden_dataset": []}` on empty input, or rounded `correction_rate` (`4` decimals) plus `{"prompt", "golden_label"}` records |
| `evaluate_sxs_vs_absolute()` | SxS vs. absolute diagnostic | Computes `sxs_winner` (`"A" \| "B" \| "TIE"`), `absolute_pass_a`/`b` (`>= min_acceptable_score`), `false_sxs_confidence` (`sxs_winner != "TIE"` and `max(score_a, score_b) < min_acceptable_score`), and `indeterminate_tie` |
| `raw_percent_agreement()` | Naive exact-match rate | Validates non-empty equal-length lists (`ValueError` otherwise); returns `round(matches / n, 4)` |
| `cohens_kappa()` | Two-rater chance-corrected IRR | Validates non-empty equal-length lists (`ValueError`); computes `(po - pe) / (1.0 - pe)` rounded to `4` decimals; if `pe >= 1.0`, returns `1.0` when `po == 1.0` else `0.0` |
| `krippendorffs_alpha()` | Multi-rater IRR with missing data | Supports `metric` in `("nominal", "interval")` (`ValueError` otherwise); ignores `None` cells and units with `< 2` valid ratings; returns `1.0` if `total_n <= 1.0`; if `de == 0.0`, returns `1.0` when `do == 0.0` else `0.0`; otherwise `round(1.0 - (do / de), 4)` |
| `calibrate_autorater()` | LLM judge audit gate | Computes `cohens_kappa` and `raw_percent_agreement` between `human_consensus` and `autorater_predictions`; `calibrated = (kappa >= min_kappa)`; emits `action` as `"approved_for_scale"` or `"recalibrate_rubric_and_examples"` |

## 5. Gherkin Scenarios

```gherkin
Feature: Human Computation Routing, Rating Formats, IRR Metrics, and Calibration

  Scenario: Routing SME vs general annotators with < 60m session cap and post-edit bootstrapping
    Given a high-risk medical domain task requiring duplicate review
    When AnnotatorScheduler routes a 75-minute session or general annotators
    Then ValueError / PermissionError enforces <= 60 minute cap and SME expertise
    When valid SME post-edits correct 1 of 4 drafts cleanly
    Then correction_rate equals 0.25 and edited drafts bootstrap a 4-item golden dataset

  Scenario: Comparing Absolute vs Relative (SxS) comparisons exposing false SxS winners and ties
    Given two model outputs that both contain factual errors scored side-by-side and independently rated 1/5 and 2/5
    When evaluating absolute scores vs relative preference
    Then SxS crowns a winner despite neither meeting quality bar
    And SxS ties emit zero quality signal without absolute rubrics

  Scenario: Exposing the skewed-prevalence trap where raw percent agreement masks low Cohen's Kappa
    Given two raters agreeing 90% overall where 95% of items are "pass" and they disagree on almost every "fail"
    When computing raw percent agreement vs Cohen's Kappa
    Then raw_percent_agreement equals 0.90 while cohens_kappa drops sharply toward 0 (< 0.20)

  Scenario: Computing multi-rater Krippendorff's Alpha with missing annotations for rubric validation
    Given 4 raters scoring 5 items on a 1-5 scale including missing None values
    When computing Krippendorff's Alpha before and after rubric alignment
    Then ambiguous discordant ratings yield alpha < 0.67 triggering rubric revision
    And aligned ratings yield alpha >= 0.80

  Scenario: Calibrating an AI autorater against human golden consensus
    Given human consensus labels and autorater predictions
    When calibrate_autorater evaluates agreement via Cohen's Kappa
    Then unaligned autorater (< 0.70 kappa) is flagged for rubric recalibration while aligned autorater (>= 0.70) passes
```
