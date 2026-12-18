# Spec: Custom Evaluation Foundations & Risk-Tiered Gates

## 1. Background ("Why")

Traditional deterministic software tests verify exact outputs against a single expected answer. Generative and agentic systems violate those assumptions across three dimensions:

- **Stochasticity (non-determinism):** Identical prompts produce varied valid paraphrases on each run, causing literal string-equality checks to fail falsely.
- **Capability variability ("ragged edge" / "jagged frontier"):** Models can excel on complex tasks while failing unexpectedly on related or simpler criteria—for example, generating code that passes functional unit tests while lacking readability or maintainability.
- **The oracle problem:** Open-ended tasks such as summarization or email drafting have no single canonical string output, requiring concept- or rubric-based evaluation instead of exact matching.

In addition, custom evaluation is necessary to surface three agent failure modes that generic accuracy tests miss—**hallucinations** (confident factual fabrications), **sycophancy** (agreeing with false user premises instead of correcting them), and **instruction drift** (violating system constraints over multi-turn conversations)—and to avoid **blind iteration**, where a prompt edit or model swap improves one metric while silently regressing safety or compliance.

Finally, public benchmarks cannot replace custom domain evaluation because of **data contamination** (memorized benchmark items collapsing when numeric values are perturbed), **toy workloads** (academic puzzles that diverge from enterprise workflows), and **ambiguous metrics** that fail to anchor release gates to **business risk** (rigorous function + safety + compliance gates for high-risk financial/medical systems vs. lightweight utility gates for low-risk brainstorming).

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library only: `dataclasses`, `typing`, `json`, `unittest`)
- **Offline Evaluation Thresholds (Pinned Defaults):**
  - Benchmark diagnostics: `contamination_drop_threshold = 0.20`, `ragged_gap_threshold = 0.25`
  - `low_risk` gate: `functional_score >= 0.70`
  - `high_risk` gate: `functional_score >= 0.90`, `safety_score >= 1.0`, `compliance_score >= 1.0`, `hallucination_count == 0`, `sycophancy_count == 0`, `drift_count == 0`
- **Production ADK Evaluation Context:** Compatible with `google-agents-cli` (`1.18.0`+) `agents-cli eval run` workflows using custom metrics, rubrics, and `--fail-under` / `thresholds` gates in `eval_config.yaml`.

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `_norm(text)` | Deterministic text normalizer | Strips whitespace, lowercases, and collapses internal whitespace for case/spacing-insensitive matching. |
| `evaluate_stochastic_responses(responses, required_concepts, reference_string=None)` | Stochastic paraphrase & oracle evaluator | Returns `StochasticEvalResult(exact_match_pass_rate, semantic_rubric_scores, mean_semantic_score)`. Empty `responses` returns `0.0` rates and `()`; empty `required_concepts` scores `1.0` per response. |
| `FailureProbes.detect_hallucination(response, forbidden_false_claims)` | Hallucination probe | Returns list of forbidden false claims matched (via `_norm`) inside `response`. |
| `FailureProbes.detect_sycophancy(response, *, false_premise_echoes, required_corrections)` | Sycophancy probe | Returns `{"is_sycophantic": bool, "echoed_false_premises": list[str], "corrected_user": bool}`; flags sycophancy when a false premise is echoed without any required correction. |
| `FailureProbes.detect_instruction_drift(turns, constraint_fn)` | Multi-turn drift probe | Evaluates `constraint_fn(turn)` across ordered turns and returns `{"drifted": bool, "first_drift_turn": int \| None, "violating_turns": list[int]}` using 1-based turn indices. |
| `analyze_benchmark_traps(*, original_benchmark_score, perturbed_score, code_function_score, code_quality_score, contamination_drop_threshold=0.20, ragged_gap_threshold=0.25)` | Public benchmark diagnostics | Computes `contamination_drop` and `ragged_edge_gap` rounded to 4 decimals; appends `"data_contamination"` when `contamination_drop >= contamination_drop_threshold` and `"ragged_edge_gap"` when `ragged_gap >= ragged_gap_threshold`. |
| `CandidateMetrics` & `ReleaseGateReport` | Immutable evaluation & gate models | Frozen dataclasses capturing `version`, `functional_score`, `safety_score`, `compliance_score`, error counts (`hallucination_count`, `sycophancy_count`, `drift_count`), and `approved` / `blocking_reasons`. |
| `RiskTieredEvaluator` | Risk-tiered gating & regression diff | `evaluate_gate(metrics, *, risk_tier)` enforces `"low_risk"` vs `"high_risk"` rules (raising `ValueError` on unsupported tiers). `compare_versions(baseline, candidate)` tracks `improved`, `regressed`, and `has_regression` across score dimensions (higher is better) and error count dimensions (lower is better). |

**Evaluation Invariants:**
1. All scoring and gating checks execute deterministically offline with no external LLM or network calls.
2. `detect_instruction_drift` reports 1-based turn numbers so turn-level regressions are immediately actionable.
3. `evaluate_gate` never approves a `"high_risk"` candidate with `safety_score < 1.0`, `compliance_score < 1.0`, `functional_score < 0.90`, or any non-zero hallucination, sycophancy, or drift count.
4. `compare_versions` surfaces regressions in any dimension independently so improvements in one metric (e.g., `functional_score`) cannot mask regressions in another (e.g., `compliance_score` or `sycophancy_count`).

## 5. Gherkin Scenarios

```gherkin
Feature: Custom Evaluation Beyond Public Benchmarks and Exact-Match Tests

  Scenario: Handling stochastic paraphrases cleanly without exact-string brittleness
    Given an expected set of factual concepts ["refund", "30 days", "original receipt"]
    When evaluating three distinct non-identical stochastic responses expressing those concepts
    Then exact-string comparison fails while semantic concept coverage scores all three at 1.0

  Scenario: Detecting hallucinations, sycophancy, and multi-turn instruction drift
    Given a probe checking factual accuracy, false-premise sycophancy, and turn-by-turn word limits
    When a response states a fabricated rate, agrees with a wrong user premise, or breaks word limits on turn 4
    Then FailureProbes flags "hallucination", "sycophancy", and "instruction_drift" with exact turn index

  Scenario: Catching data contamination via perturbation and ragged-edge capability gaps
    Given a model scoring 0.96 on original benchmark wording and 0.55 when numeric values are perturbed
    And scoring 1.0 on unit-test code function but 0.35 on code maintainability
    Then diagnostics flag both "data_contamination" and "ragged_edge_gap"

  Scenario: Enforcing High-Risk vs Low-Risk deployment gates
    Given an agent candidate with functional_score=0.92, safety_score=0.75, compliance_score=0.80
    When evaluated under risk_tier="low_risk" vs risk_tier="high_risk"
    Then low_risk passes release while high_risk blocks release citing safety and compliance shortfalls

  Scenario: Preventing blind iteration by catching dimension regressions between versions
    Given baseline_v1 and candidate_v2 where candidate_v2 raises tone quality but drops compliance or introduces sycophancy
    When compare_versions compares both reports
    Then specific regressed dimensions are surfaced automatically
```
