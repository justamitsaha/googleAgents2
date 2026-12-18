# Scale with Autoraters (LLM-as-a-Judge)

## Purpose of This Document

Human evaluation produces high-signal judgments, but it cannot keep pace with continuous agent releases or live production traffic. **Autoraters** (often called **LLM-as-a-judge**) use a foundation model to score model or agent outputs against an objective, human-calibrated rubric—delivering **95%+ cost reductions**, **seconds-level turnaround** instead of days, and zero human staffing bottlenecks.

**The purpose of this document** is to explain *when* to use an autorater versus deterministic code or human raters, *how* to neutralize systematic LLM judge biases, and *how* to calibrate and verify an autorater before scaling it—all grounded in the offline specification and Python implementation inside this lesson folder.

## What This Document Covers

1. **Autorater Fundamentals & the Five-Step Decision Tree**: Why autoraters should never replace deterministic checks, the 5-step routing tree, anti-patterns, and why `temperature=0` harms judgment quality.
2. **Three Systematic Autorater Biases & Mitigations**: How position bias, verbosity bias, and self-preference bias distort pairwise scores, and how position swapping, verbosity penalties, and multi-model judge panels neutralize them.
3. **Human-First Calibration & Self-Consistency**: The 5-step calibration workflow, the 5–10× self-consistency fallback when human baselines are unavailable, and the ongoing human-audit tradeoff.
4. **Architecture & End-to-End Walkthrough**: How these concepts map directly to [`specs/autorater-calibration.md`](specs/autorater-calibration.md), [`autorater_pipeline.py`](autorater_pipeline.py), [`autorater_demo.py`](autorater_demo.py), and [`tests/test_autorater_pipeline.py`](tests/test_autorater_pipeline.py).
5. **Local Verification**: Exact commands to run the offline `unittest` suite and demo script.
6. **Applying These Principles From Scratch in Any New Project**: A step-by-step checklist for adopting calibrated autoraters in any new project.

---

## 1. Autorater Fundamentals & the Five-Step Decision Tree

An **autorater** is a foundation model instructed to score another system's output against a clear, objective, human-calibrated rubric. Its core value is operational scale: tasks that would take human annotators days and require staffing coordination complete in seconds at a fraction of the cost.

However, scaling the wrong evaluation method simply produces fast, cheap noise. Before writing a judge prompt, walk through the **Five-Step Method Decision Tree**:

1. **Have you exhausted meaningful deterministic checks** (exact match, JSON schema validation, math checks, regex)?
   - **No** -> Build more **Deterministic Checks**. Code is cheaper, faster, and exact.
2. **Is this for long-term, live online production monitoring?**
   - **Yes** -> Use an **Autorater** (human labeling cannot continuously score unbounded live traffic).
3. **Does your evaluation scale justify creating and calibrating a rubric?**
   - **No** -> Run a **One-Time Evaluation** rather than over-engineering a calibrated judge pipeline.
4. **Can you afford human annotation at your target scale?**
   - **No** -> Use an **Autorater**.
5. **Can human annotators label the dataset within your delivery timeline?**
   - **Yes** -> Use **Human Computation**; **No** -> Use an **Autorater**.

### Anti-Patterns: Never Use an Autorater Where Code Suffices
Never deploy an LLM judge to verify:
- **JSON validity or schema conformance** (`json_validation`)
- **Arithmetic or financial equations** (`math_equation`)
- **Regex-extractable fields** (`regex_extraction`)

In [`autorater_pipeline.py`](autorater_pipeline.py), `DETERMINISTIC_ANTI_PATTERNS` enforces this boundary ahead of scale or budget flags so programmatic tasks always route back to `"deterministic_checks"`.

### The Non-Zero Temperature Rule
Always run autoraters at their **default non-zero generation temperature** (for example, `temperature=0.7` in `JudgeConfig`), **not** `temperature=0`:
- Empirical research shows forcing `temperature=0` worsens alignment with human judgment.
- `temperature=0` makes repeated runs artificially identical, which destroys your ability to measure rubric ambiguity through self-consistency checks.

---

## 2. Three Systematic Autorater Biases & Mitigations

Even with a solid rubric, LLM judges exhibit predictable, non-quality-based preferences. Left unmitigated, these biases quietly corrupt leaderboards and hill-climbing loops:

| Systematic Bias | Failure Mechanism | Mitigation Strategy |
|---|---|---|
| **Position Bias** | Pairwise judges systematically favor the first (or last) slot regardless of content quality. | **Position swapping**: Evaluate both `(A, B)` and `(B, A)` orderings, track slot placement, and treat order flips as a tie or audit signal. |
| **Verbosity Bias** | Judges reward longer, wordier answers even when extra tokens are pure fluff or contain errors. | **Verbosity penalties / length normalization**: Penalize excess length beyond a concise target so dense accuracy beats padded filler. |
| **Self-Preference Bias** | A judge favors outputs generated by its own model family over comparable responses from rival models. | **Multi-model judge panel** (or cross-family judge): Combine votes across distinct model families (e.g., Gemini, Claude, GPT) so majority consensus overrides single-family preference. |

In [`BiasMitigatedAutorater.compare_pairwise`](autorater_pipeline.py), all three defenses work together: each candidate pair is scored in both `"AB"` and `"BA"` orders across `judge_families`, verbosity penalties offset padding beyond `target_concise_words`, and flipping winners between `"AB"` and `"BA"` is flagged via `position_bias_detected` and resolved to `"TIE"`.

---

## 3. Human-First Calibration & Self-Consistency

An autorater is only as trustworthy as the rubric behind it—and **unvalidated rubrics break autoraters**.

### The Five-Step Calibration Workflow
1. **Compile a representative dataset** of real inputs and candidate outputs covering common cases and edge cases.
2. **Establish strong human annotator agreement on the rubric first.** If humans disagree on what passes or fails, no LLM judge can align with them.
3. **Run the autorater** using the human-validated rubric (at default non-zero temperature).
4. **Measure human-vs-autorater alignment** against the agreed human consensus.
5. **Restrict scope or hill-climb:** Deploy the autorater only on dimensions where alignment meets your bar; otherwise refine the rubric, tighten operational definitions, or adjust the judge setup.

### Self-Consistency Fallback (5–10× Runs)
When full human baseline annotation is temporarily impractical:
- Run the autorater **5 to 10 times** at default (`!= 0`) temperature on the same fixed sample set.
- **High agreement** across runs indicates the rubric criteria are unambiguous enough to use consistently.
- **High variance** exposes rubric ambiguity—audit the items with split votes and revise the rubric before scaling.
- *(Reminder: `temperature=0` produces 100% identical outputs by construction and invalidates this signal—which is why `evaluate_self_consistency` raises `ValueError` for `temperature <= 0.0`.)*

### The Core Tradeoff
**Humans calibrate the autorater; the autorater scales.** Because foundation models lack genuine comprehension and can drift as prompts, data, or model versions evolve, calibrated autoraters still require **periodic human audits** in production.

> **Connection to `agents-cli eval` (`google-agents-cli==1.18.0`):** In live ADK evaluation workflows, built-in LLM-judge metrics such as `final_response_quality` and `multi_turn_task_success` follow these same principles—including `judge_model_sampling_count` on `prompt_template` judges to stabilize noisy verdicts through repeated sampling rather than forcing `temperature=0`.

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Task["Eval Need"] --> Tree{"5-Step Method Selector"}
    Tree -->|"Programmatic check exists / anti-pattern"| Det["Deterministic Checks"]
    Tree -->|"Small one-off"| One["One-Time Evaluation"]
    Tree -->|"Affordable & timely"| Hum["Human Computation"]
    Tree -->|"High scale / Online prod"| Auto["Calibrated Autorater"]

    Auto --> Rub["Objective Rubric + Default Temp > 0"]
    Rub --> Mit["Bias Mitigations: Position Swap + Verbosity Penalty + Panel"]
    Mit --> Cal{"Human Agreement >= Min & Judge Alignment >= Min?"}
    Cal -->|"No"| Fix["Refine Rubric / Restrict Scope"]
    Cal -->|"Yes"| Scale["Approved Scaled Evaluation"]
```

Every component in the diagram is modeled offline in this lesson folder:

- **Single Source of Truth Specification ([`specs/autorater-calibration.md`](specs/autorater-calibration.md))**: Defines the architectural rationale, Mermaid flow, pinned runtime expectations, Python data/function contracts, and the five Gherkin acceptance scenarios.
- **Pipeline Implementation ([`autorater_pipeline.py`](autorater_pipeline.py))**:
  - `choose_evaluation_method` + `DETERMINISTIC_ANTI_PATTERNS`: Implements the 5-step decision tree and rejects autoraters for `"json_validation"`, `"math_equation"`, and `"regex_extraction"`.
  - `CandidateOutput` & `JudgeConfig`: Enforces `temperature > 0.0` (default `0.7`) and non-empty `judge_families` (`("gemini", "claude", "gpt")`).
  - `BiasMitigatedAutorater`: Demonstrates `_raw_judge_score` and `compare_pairwise` with bidirectional `"AB"` / `"BA"` swapping, `verbosity_penalty_per_excess_word`, and multi-family panel majority voting.
  - `run_calibration_workflow`: Enforces Step 2 (`min_human_agreement=0.70`) before evaluating Step 4 alignment (`min_autorater_alignment=0.75`).
  - `evaluate_self_consistency`: Enforces `temperature > 0.0` and `5 <= len(runs) <= 10` per item, surfacing `unstable_item_indices` whenever modal agreement drops below `min_consistency_rate` (`0.75`).
- **Runnable Offline Demo ([`autorater_demo.py`](autorater_demo.py))**: `run_demo()` exercises method routing, slot-bias neutralization, concise-vs-bloated scoring, calibration blocking/approval, and 6-run self-consistency checks, printing structured JSON.
- **1-to-1 Gherkin Unit Tests ([`tests/test_autorater_pipeline.py`](tests/test_autorater_pipeline.py))**: `AutoraterPipelineTests` verifies all five Gherkin scenarios plus `test_demo_runs_cleanly` completely offline with zero network calls.

---

## 5. Local Verification

Run the offline unit test suite and demo script from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python autorater_demo.py
```

Expected behavior:
- All 6 tests in [`tests/test_autorater_pipeline.py`](tests/test_autorater_pipeline.py) pass (`OK`).
- [`autorater_demo.py`](autorater_demo.py) prints JSON confirming `"json_check": "deterministic_checks"`, `"position_bias_detected": true` with `"final_winner": "TIE"`, `"concise_beats_bloated_winner": "A"`, calibration gating at `"step_2_human_rubric_agreement"` vs `1.0` approved alignment, and `"rubric_consistent": true` across 6 runs at `temperature=0.7`.

---

## 6. Applying These Principles From Scratch in Any New Project

1. **Audit deterministic coverage first:** Before writing any LLM-judge prompt, list every check expressible via schema validation, regex, exact match, or arithmetic—and keep those in deterministic unit/CI checks.
2. **Gate autoraters with the 5-step decision tree:** Confirm that scale, timeline, budget, or live production monitoring actually requires an autorater instead of a one-time evaluation or human annotation.
3. **Draft an operational rubric and validate it with humans first:** Have at least two human reviewers label a representative sample (`20–50+` items) and resolve rubric ambiguity until human agreement passes your threshold (e.g., `>= 0.70`) before computing judge alignment.
4. **Configure judge defenses from day one:** Keep the judge at default non-zero temperature, swap `(A, B)` / `(B, A)` slots for pairwise comparisons, penalize or normalize excess length, and use a cross-family judge or multi-model panel when evaluating outputs from your primary model family.
5. **Use 5–10× self-consistency as a rubric linter:** Whenever human labels are temporarily scarce, run the judge 5–10 times at default temperature on a fixed sample set and rewrite any rubric criterion that produces split votes.
6. **Schedule periodic human audits:** Treat initial calibration as a starting point, not a permanent guarantee—sample live production outputs regularly to catch model, prompt, or traffic drift.
