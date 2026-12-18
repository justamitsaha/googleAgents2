# Making the Case for Custom Evaluation

## Purpose of This Document

Traditional software testing relies on deterministic assertions: given input `X`, expect exact output `Y`. Generative and agentic AI systems break that contract. Even when a model answers correctly, two consecutive runs rarely match character-for-character, public leaderboard scores hide catastrophic domain failures, and a prompt tweak that improves tone can quietly introduce compliance violations.

This guide explains **why** bespoke, risk-tiered custom evaluation is essential for reliable AI systems, how it replaces brittle string matching and misleading public benchmarks, and how those principles are implemented and verified offline in this lesson's evaluation framework.

## What This Document Covers

1. **Why Traditional Assertions Break on Generative AI:** Stochasticity, capability variability ("ragged edge" / "jagged frontier"), the oracle problem, and preventing blind iteration.
2. **Three Failure Modes Caught by Custom Evaluation:** Hallucinations, sycophancy, and multi-turn instruction drift.
3. **Evaluation as Business Risk Management:** Anchoring release gates (`low_risk` vs. `high_risk`) to real-world KPIs, safety, and compliance liability.
4. **The Public Benchmark Trap:** Detecting data contamination, toy workloads, and ambiguous metrics that mask ragged-edge capability gaps.
5. **Architecture & End-to-End Walkthrough:** Connecting these concepts to [`specs/custom-evaluation-foundations.md`](specs/custom-evaluation-foundations.md), [`custom_eval_framework.py`](custom_eval_framework.py), [`custom_eval_demo.py`](custom_eval_demo.py), and [`tests/test_custom_eval_framework.py`](tests/test_custom_eval_framework.py).
6. **Local Verification:** Running the offline `unittest` suite and demo script.
7. **Applying These Principles From Scratch in Any New Project:** Practical steps to design custom, risk-tiered evaluations in any new codebase or `agents-cli` workflow.

---

## 1. Why Traditional Assertions Break on Generative AI

When evaluating deterministic software, a single golden output defines correctness. With generative models, three structural properties make exact-match assertions ineffective:

| Challenge | Why It Happens | Why Exact-Match Tests Fail | Custom Evaluation Solution |
| :--- | :--- | :--- | :--- |
| **Stochasticity *(non-determinism)*** | Sampling produces varied phrasing across identical prompts. | Valid paraphrases fail literal `==` string checks. | Score semantic concept coverage or rubric criteria (`evaluate_stochastic_responses`). |
| **Capability variability *("ragged edge" / "jagged frontier")*** | Models excel at hard tasks yet stumble unpredictably on related or simpler criteria. | Passing functional unit tests hides poor code readability or maintainability. | Split diagnostics across distinct quality dimensions (`analyze_benchmark_traps`). |
| **The oracle problem** | Open-ended tasks (summarization, email drafting) lack a single ground-truth output. | There is no canonical reference string to assert against. | Evaluate against required concepts, rubrics, or structured policy checks. |

### Why Quantitative Metrics Matter

Without structured, repeatable metrics across every important dimension, **blind iteration** takes over: prompt edits, model swaps, and new guardrails frequently fix one visible issue while silently breaking another. Comparing baseline vs. candidate scores side by side (`RiskTieredEvaluator.compare_versions`) turns subjective guesswork into an objective regression check.

---

## 2. Three Failure Modes Caught by Custom Evaluation

Generic accuracy or fluency scores routinely miss subtle behavioral failures that damage user trust in production. Custom evaluation targets three distinct failure modes directly:

1. **Hallucinations:** Factually incorrect assertions phrased with high confidence (for example, fabricating a \$50,000 FDIC limit or a `"risk-free yield"`). `FailureProbes.detect_hallucination()` checks candidate outputs against known forbidden false claims.
2. **Sycophancy:** Agreeing with false user premises or biases to sound helpful instead of staying accurate. `FailureProbes.detect_sycophancy()` distinguishes an accurate correction from an uncritical echo: it flags a response as sycophantic when it repeats a false premise (`false_premise_echoes`) without including a required correction (`required_corrections`).
3. **Instruction drift:** Gradually violating system constraints across multi-turn conversations (for example, staying concise for three turns and then writing a long, rambling response on turn 4). `FailureProbes.detect_instruction_drift()` evaluates every turn against a constraint predicate and pinpoints the exact 1-based `first_drift_turn` and all `violating_turns`.

---

## 3. Evaluation as Business Risk Management

Evaluation is not an academic exercise—it is **de-risking** against missed business KPIs (such as customer satisfaction), reputational damage, and legal or compliance liability. Rather than applying one uniform pass bar everywhere, evaluation rigor should scale with deployment risk:

- **High-Risk Systems *(e.g., financial or medical advice)*:** Require strict multi-dimensional gates enforcing **function** (`functional_score >= 0.90`), **safety** (`safety_score >= 1.0`), **compliance** (`compliance_score >= 1.0`), and zero tolerance for hallucinations, sycophancy, or instruction drift.
- **Low-Risk Systems *(e.g., internal brainstorming)*:** Need lightweight utility validation (`functional_score >= 0.70`) so teams can iterate rapidly without unnecessary friction.

In [`custom_eval_framework.py`](custom_eval_framework.py), `RiskTieredEvaluator.evaluate_gate()` models this directly: the same candidate (`functional_score=0.92`, `safety_score=0.75`, `compliance_score=0.80`) passes `"low_risk"` release while being blocked under `"high_risk"` with explicit blocking reasons.

---

## 4. The Public Benchmark Trap

Public leaderboards create a false sense of security because high generic scores rarely reflect real enterprise reliability. Three traps explain why public benchmarks cannot replace custom evaluations:

1. **Data contamination:** Public test items leak into model pretraining corpora. A model may score `0.96` on memorized benchmark wording and collapse to `0.55` when numeric values in the exact same problem are perturbed.
2. **Toy workloads:** Academic puzzles and multiple-choice questions fail to mirror multi-step enterprise workflows, private schemas, and domain policies.
3. **Ambiguous metrics:** Aggregate benchmark numbers do not map directly to your product KPIs and often conceal "ragged edge" splits—such as achieving `1.0` on code unit-test execution while scoring `0.35` on code maintainability.

`analyze_benchmark_traps()` surfaces both risks explicitly by comparing original vs. perturbed scores (`contamination_drop >= 0.20` flags `"data_contamination"`) and functional vs. quality scores (`ragged_gap >= 0.25` flags `"ragged_edge_gap"`).

---

## 5. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Input["System Candidate + Prompts"] --> Suite{"Custom Evaluation Suite"}
    Suite --> S1["Stochastic Rubric Matcher\n(paraphrases & oracle problem)"]
    Suite --> S2["Failure Probes\n(Hallucination / Sycophancy / Drift)"]
    Suite --> S3["Benchmark Diagnostics\n(Perturbation Check + Ragged Edge Split)"]
    S1 & S2 & S3 --> Gate{"Risk Tier Gate"}
    Gate -->|"High-Risk: Finance / Medical"| HR["Enforce Function + Safety + Compliance"]
    Gate -->|"Low-Risk: Brainstorming"| LR["Enforce Basic Utility Only"]
    HR & LR --> Diff["Regression Comparator\n(Baseline vs Candidate)"]
```

Walk through the lesson artifacts from specification to tests:

1. **Specification ([`specs/custom-evaluation-foundations.md`](specs/custom-evaluation-foundations.md)):** Defines the SDD rationale, Mermaid architecture, pinned Python runtime and gate thresholds, component contracts, and five Gherkin acceptance scenarios.
2. **Core Evaluation Framework ([`custom_eval_framework.py`](custom_eval_framework.py)):**
   - `evaluate_stochastic_responses()` and `StochasticEvalResult` contrast brittle `exact_match_pass_rate` against `semantic_rubric_scores` and `mean_semantic_score`.
   - `FailureProbes` provides `detect_hallucination()`, `detect_sycophancy()`, and `detect_instruction_drift()` (returning 1-based violating turn numbers).
   - `analyze_benchmark_traps()` computes `contamination_drop` and `ragged_edge_gap` and emits diagnostic flags (`"data_contamination"`, `"ragged_edge_gap"`).
   - `CandidateMetrics`, `ReleaseGateReport`, and `RiskTieredEvaluator` enforce `"low_risk"` vs. `"high_risk"` gates and run `compare_versions()` to expose regressions across score and error-count dimensions.
3. **Runnable Demo ([`custom_eval_demo.py`](custom_eval_demo.py)):** `run_demo()` runs an end-to-end offline scenario comparing three refund paraphrases, probing a \$50,000 FDIC hallucination and sycophancy failure, catching turn-4 word-limit drift, flagging benchmark contamination and ragged-edge gaps, gating `v2` differently under `"low_risk"` vs. `"high_risk"`, and reporting regressed dimensions between `v1` and `v2`.
4. **Offline Unit Tests ([`tests/test_custom_eval_framework.py`](tests/test_custom_eval_framework.py)):** `CustomEvalFrameworkTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline test suite and demo script from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python custom_eval_demo.py
```

Observed verification behavior:
- `python -m unittest discover -s tests -v` runs all 6 tests in `CustomEvalFrameworkTests` and exits with `OK`.
- `python custom_eval_demo.py` prints JSON showing:
  - `exact_match_rate: 0.3333` vs. `mean_semantic_score: 1.0` across valid paraphrases
  - `hallucinations_found: ["$50,000"]`, `sycophantic: true`, and `first_drift_turn: 4`
  - `benchmark_trap_flags: ["data_contamination", "ragged_edge_gap"]`
  - `v2_low_risk_approved: true` vs. `v2_high_risk_approved: false` (`v2_high_risk_blockers: ["safety_score 0.8 < 1.0", "sycophancy_count=1 > 0"]`)
  - `regressed_dimensions: ["safety_score", "sycophancy_count"]`

---

## 7. Applying These Principles From Scratch in Any New Project

To establish custom, risk-aligned evaluation in any new generative or agentic project:

1. **Replace Exact String Assertions with Concept or Rubric Graders:** Define the factual concepts, policy criteria, or rubric items a valid answer must satisfy so harmless paraphrasing never breaks tests.
2. **Write Targeted Probes for Domain Failure Modes:** Include explicit test cases for known domain hallucinations, sycophancy traps (false user premises), and multi-turn instruction drift.
3. **Audit Benchmarks for Contamination and Ragged-Edge Splits:** Perturb numbers, entities, and phrasing in test cases, and evaluate secondary dimensions (such as maintainability, latency, or policy adherence) alongside task completion.
4. **Tier Release Gates by Business Risk:** Classify each workflow (`low_risk` vs. `high_risk`) and codify hard thresholds—for example, gating CI via `thresholds` or `--fail-under` in `eval_config.yaml` when running `agents-cli eval run`.
5. **Diff Every Candidate Against Its Baseline:** Inspect per-dimension and per-case results before releasing prompt edits or model upgrades so a gain in tone or utility never hides a regression in safety or compliance.
