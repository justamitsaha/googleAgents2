# Discovering Human Computation for Agentic Evaluation

## Purpose of This Document

Ad-hoc "vibe testing" gives teams false confidence: it is subjective, impossible to reproduce, and blind to subtle regressions whenever you update a prompt, tool schema, or model version. Yet simply putting humans in front of model outputs without clear task formats, expertise routing, fatigue caps, and statistical agreement checks just replaces model noise with rater noise.

This guide explains **human computation** as an engineering discipline—how to design offline human evaluation tasks, route work between Subject Matter Experts (SMEs) and general annotators, avoid the blind spots of Side-by-Side (SxS) rankings and raw percent agreement, measure chance-corrected inter-rater reliability (Cohen's Kappa and Krippendorff's Alpha), and use human consensus both as a launch gate and to continuously calibrate AI autoraters.

## What This Document Covers

1. **Systematic Human Computation vs. Vibes vs. HITL:** Why offline structured evaluation differs from live runtime intervention.
2. **Generation vs. Rating Tasks:** Choosing between creating golden trajectories/labels and the five primary rating formats—including post-editing to bootstrap golden datasets.
3. **Annotator Selection, Routing & Quality Controls:** Matching domain risk to SMEs vs. general annotators, preferring duplicate work and peer auditing, and enforcing a `<= 60` minute session cap.
4. **Absolute Ratings vs. Relative Comparisons (SxS):** Understanding quality signal, cognitive load, reusability, false SxS winners, and indeterminate ties.
5. **Inter-Annotator Agreement & Autorater Calibration:** Why raw percent agreement fails on skewed data, how Cohen's Kappa (`κ`) and Krippendorff's Alpha (`α`) measure true agreement, and how human consensus prevents autorater drift.
6. **Architecture & End-to-End Walkthrough:** Mapping every concept to [`specs/human-computation-workflow.md`](specs/human-computation-workflow.md), [`human_computation.py`](human_computation.py), [`human_eval_demo.py`](human_eval_demo.py), and [`tests/test_human_computation.py`](tests/test_human_computation.py).
7. **Local Verification:** Running the offline unit tests and demo script.
8. **Applying These Principles From Scratch in Any New Project:** A concrete checklist for adopting human computation in any agentic project.

---

## 1. Systematic Human Computation vs. Vibes vs. HITL

Before writing a rubric or recruiting raters, separate three distinct modes of human involvement:

| Approach | Execution Context | Governance & Reproducibility | Primary Role |
| :--- | :--- | :--- | :--- |
| **Vibe testing** | Ad-hoc manual chatting | Subjective, non-reproducible, blind to prompt-change regressions | Fails as a production quality signal |
| **Human-in-the-Loop (HITL)** | **Live runtime** agent execution | Pauses an active workflow for approval or correction on a single live run | Runtime safety & exception handling |
| **Human computation** | **Offline** evaluation & dataset curation | Written guidelines, standardized task formats, and statistical agreement checks | Building golden datasets, gating launches, and calibrating autoraters |

Human computation treats human judgment as structured measurement rather than casual inspection.

---

## 2. Generation vs. Rating Tasks

Human computation work falls into two complementary categories:

### Generation Tasks (Creating Ground Truth)
Humans author the target reference data—variously called a **golden dataset**, **golden label**, **validation set**, or **ground truth**. For agentic systems, ground truth goes beyond final text answers to include **ideal tool calls, exact parameters, and multi-step reasoning trajectories**.

### Rating Tasks (Five Primary Formats)
When evaluating existing model or agent outputs, choose the format that matches the signal you need:

1. **Rating & absolute scoring:** Numeric Likert scales (such as `1–5`) or binary thumbs-up/thumbs-down against a standalone quality bar.
2. **Relative comparison (SxS):** Side-by-side preference ranking comparing two candidate outputs.
3. **Error categorization & span highlighting:** Tagging specific failure spans inside an output (for example, an unsupported hallucination).
4. **Critique & open-ended feedback:** Qualitative written explanations diagnosing *why* an output succeeded or failed.
5. **Correction & post-editing:** Asking humans to edit model drafts directly. This simultaneously measures the **correction rate** (how often drafts needed fixes) while bootstrapping clean **golden labels** from the edited text.

---

## 3. Annotator Selection, Routing & Quality Controls

Even a well-written rubric fails if tasks go to the wrong people or run too long:

- **Subject Matter Experts (SMEs):** Doctors, lawyers, and domain engineers are mandatory for specialized, high-risk domains (`domain_risk="high"`). Because SMEs are expensive and scarce, reserve them for tasks where non-experts cannot judge correctness or safety.
- **General annotators:** Cost-effective scale for tone, formatting, readability, and baseline checks where specialized domain credentials are unnecessary.
- **Duplicate work vs. single-rater labeling:** Prefer **duplicate work** (assigning multiple raters to each item) over single-rater labeling so you can measure inter-rater agreement and spot ambiguous rubric wording early, paired with **peer auditing** for quality spot-checks.
- **Fatigue limits (`<= 60` minutes):** Cap annotation sessions under one hour (`1..60` minutes) to prevent cognitive fatigue from silently degrading label consistency late in a batch.

---

## 4. Absolute Ratings vs. Relative Comparisons (SxS)

Teams often reach for Side-by-Side (SxS) comparisons because raters find them fast and easy, only to discover later that SxS wins do not translate into shippable quality.

| Dimension | Absolute Ratings | Relative Comparisons (SxS) |
| :--- | :--- | :--- |
| **Quality signal** | Measures true standalone quality against a defined bar | Preference only—the winner can still be wrong or unsafe, and ties emit no insight |
| **Cognitive load & agreement** | Higher cognitive load; lower agreement without tight rubrics | Low cognitive load; higher inter-rater agreement |
| **Reusability & version scope** | Reusable long-term; works on a single initial build | Transient and version-coupled; requires `>= 2` builds to compare |

Two specific failure modes make pure SxS dangerous without an absolute bar:
- **False SxS confidence:** Candidate A scores `2/5` and Candidate B scores `1/5` because both contain factual errors. SxS crowns `"A"` as the winner even though neither output meets a minimum acceptable bar (such as `4/5`).
- **Indeterminate ties:** When two outputs tie (`score_a == score_b`), SxS tells you nothing about whether both outputs were excellent or both were unacceptable.

---

## 5. Inter-Annotator Agreement & Autorater Calibration

### Why Raw Percent Agreement Misleads
Imagine two raters reviewing 20 outputs where 95% of items are `"pass"` and only 1 item per rater is `"fail"`, and they disagree on the failing items. Raw exact-match agreement is `90%` (`0.90`), which looks healthy—yet the raters failed to agree on the rare failure cases that matter most. Because raw percent agreement ignores **chance agreement**, skewed label distributions make unreliable rubrics appear solid.

### Chance-Corrected Metrics: Cohen's Kappa (`κ`) and Krippendorff's Alpha (`α`)
- **Cohen's Kappa (`κ`):** Measures chance-corrected agreement between **two raters** using `κ = (p_o - p_e) / (1 - p_e)`, where `p_o` is observed agreement and `p_e` is expected agreement by chance. On the skewed example above, `κ` drops sharply below `0.20` (even turning negative), immediately exposing the disagreement on minority `"fail"` items.
- **Krippendorff's Alpha (`α`):** The gold-standard reliability metric for production annotation pipelines because it supports **3 or more raters**, tolerates **missing labels** (`None` when not every rater scores every item), and handles both **categorical (`nominal`)** and **numeric (`interval`)** scales (`α = 1 - D_o / D_e`). Low `α` (such as `< 0.67`) signals that guidelines and rubrics need refinement before trusting the dataset; high `α` (such as `>= 0.80`) confirms rubric alignment.

### The Dual Role of Human Consensus Data
Once human raters achieve high agreement, the resulting **human consensus baseline** serves two purposes:
1. **Production launch validation gateway:** Verifying an agent meets quality and safety bars before release.
2. **Ongoing calibration and auditing of AI autoraters:** Measuring LLM-as-a-judge predictions against human consensus (for example, requiring `κ >= 0.70`) so **judge drift** is caught and recalibrated before scaling automated evaluations.

---

## 6. Architecture & End-to-End Walkthrough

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

Inspect each artifact in this lesson directory to see how these safeguards are implemented and verified offline:

1. **Specification ([`specs/human-computation-workflow.md`](specs/human-computation-workflow.md)):** Defines the SDD rationale, visual architecture, pinned governance thresholds (`MAX_SESSION_MINUTES = 60`, `min_acceptable_score = 4`, `min_kappa = 0.70`), component contracts, and five Gherkin acceptance scenarios.
2. **Core Module ([`human_computation.py`](human_computation.py)):**
   - `AnnotatorProfile`, `TaskAssignment`, and `AnnotatorScheduler.assign_task()` enforce `1 <= session_minutes <= 60` (`ValueError`), SME-only routing for `domain_risk="high"` (`PermissionError`), minimum two annotators for `duplicate_work` (`ValueError`), and valid `distribution_mode` (`"duplicate_work"` or `"peer_audit"`).
   - `PostEditSample` and `bootstrap_gold_from_post_edits()` calculate `correction_rate` (comparing whitespace-stripped `model_draft` vs. `edited_text`) and emit `{"prompt", "golden_label"}` golden dataset records.
   - `evaluate_sxs_vs_absolute()` contrasts relative `sxs_winner` (`"A"`, `"B"`, or `"TIE"`) against `min_acceptable_score`, flagging `false_sxs_confidence` and `indeterminate_tie`.
   - `raw_percent_agreement()` and `cohens_kappa()` compute naive vs. chance-corrected agreement for two raters, exposing skewed-prevalence traps.
   - `krippendorffs_alpha()` computes multi-rater agreement across `nominal` or `interval` scales while cleanly skipping `None` entries and units with fewer than 2 valid ratings.
   - `calibrate_autorater()` checks `cohens_kappa` between `human_consensus` and `autorater_predictions`, returning `"approved_for_scale"` when `kappa >= min_kappa` or `"recalibrate_rubric_and_examples"` otherwise.
3. **Offline Demo ([`human_eval_demo.py`](human_eval_demo.py)):** `run_demo()` exercises SME medical routing, post-edit bootstrapping, false SxS confidence on a `(2, 1)` pair, the `90%` vs. `-0.0526` Kappa skewed-prevalence trap, Krippendorff's Alpha rising from `-0.2394` to `0.8995` after rubric alignment, and weak (`kappa: 0.0`) vs. strong (`kappa: 0.75`) autorater calibration.
4. **Unit Tests ([`tests/test_human_computation.py`](tests/test_human_computation.py)):** `HumanComputationTests` maps 1-to-1 to all five Gherkin scenarios in the spec plus `test_demo_runs_cleanly`.

---

## 7. Local Verification

Run the offline unit test suite and demo script from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python human_eval_demo.py
```

Observed verification behavior:
- `python -m unittest discover -s tests -v` runs 6 tests in `HumanComputationTests` and passes (`OK`).
- `python human_eval_demo.py` outputs JSON showing:
  - `assigned_annotators`: `["sme-md-1", "sme-md-2"]`
  - `post_edit_correction_rate`: `0.5`
  - `sxs_false_confidence_on_poor_pair`: `true`
  - `skewed_raw_percent`: `0.9` alongside `skewed_cohens_kappa`: `-0.0526`
  - `krippendorff_alpha_ambiguous`: `-0.2394` vs. `krippendorff_alpha_aligned`: `0.8995`
  - `weak_autorater`: `calibrated: false` (`kappa: 0.0`, `action: "recalibrate_rubric_and_examples"`)
  - `strong_autorater`: `calibrated: true` (`kappa: 0.75`, `action: "approved_for_scale"`)

---

## 8. Applying These Principles From Scratch in Any New Project

To establish reliable human computation and autorater calibration in any new agentic project:

1. **Separate Live HITL from Offline Human Computation:** Use HITL only for live runtime approvals, and run dataset curation and model evaluation offline with written rubrics and standardized schemas.
2. **Enforce Routing & Fatigue Guardrails in Code:** Gate high-risk domain tasks to verified SMEs, require duplicate annotations (`>= 2` raters per item) on rubric-sensitive sets, and cap annotation sessions at `<= 60` minutes.
3. **Pair SxS with Absolute Quality Bars:** Never ship based on side-by-side preference alone—attach an absolute minimum score threshold so "best of two bad outputs" and ties cannot mask quality failures.
4. **Bootstrap Golden Sets via Post-Editing:** When SMEs already review or fix agent drafts, log both the original draft and final edit to track correction rates and grow your golden dataset automatically.
5. **Gate Datasets & Autoraters on Chance-Corrected IRR:** Reject raw percent agreement on imbalanced labels; require chance-corrected agreement (Cohen's Kappa `κ` for two raters, Krippendorff's Alpha `α` for 3+ raters or sparse matrices) before treating labels as golden consensus or trusting an LLM judge at scale.
