# Spec: Scaling Evaluation with Bias-Mitigated & Calibrated Autoraters

## 1. Background ("Why")

- **Purpose**: Provide a deterministic, offline-verifiable specification for scaling generative and agentic system evaluation with **LLM-as-a-judge autoraters**—combining a 5-step evaluation method decision tree, systematic bias mitigations, human-grounded calibration, and repeated-run self-consistency checks.
- **Why scale with autoraters**: Foundation-model judges score outputs against an objective, human-calibrated rubric with common cost reductions of **95%+**, turnaround in **seconds** instead of days, and zero human staffing bottlenecks.
- **Why deterministic routing and anti-pattern guardrails sit outside the LLM**:
  - Probabilistic LLM judges must never replace exact programmatic checks. Using an autorater for `json_validation`, `math_equation`, or `regex_extraction` wastes compute and introduces avoidable error where deterministic code is cheaper and exact.
- **Why non-zero default temperature is enforced**:
  - Setting `temperature=0.0` degrades alignment with human judgment and makes repeated runs artificially identical, invalidating self-consistency checks. `JudgeConfig` and `evaluate_self_consistency` therefore reject `temperature <= 0.0`.
- **Why bias mitigations and human-first calibration are mandatory**:
  - Unmitigated judges exhibit **position bias** (favoring slot 1/last slot), **verbosity bias** (rewarding wordy fluff), and **self-preference bias** (favoring their own model family).
  - Humans calibrate the autorater and the autorater scales, but autoraters lack genuine comprehension and can drift over time. Unvalidated rubrics break autoraters, so human annotator agreement must be established before trusting autorater-to-human alignment, followed by periodic human audits.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| Python | `>=3.11` (verified on `3.15.3`) | Runtime for `dataclasses`, `X \| Y` type unions, `collections.Counter`, and `unittest` |
| Python Standard Library | Built-in (`collections`, `dataclasses`, `json`, `pathlib`, `typing`, `unittest`) | Zero-network, offline execution of routing, bias simulation, calibration, and self-consistency |
| `google-agents-cli` *(optional, live evals)* | `==1.18.0` | Lifecycle CLI (`agents-cli eval`) for running LLM-judge metrics (`final_response_quality`, `multi_turn_task_success`, `judge_model_sampling_count`) against live agents |

## 4. Technical Design

### 4.1 Method Routing & Anti-Pattern Guardrails (`autorater_pipeline.py`)
- **`DETERMINISTIC_ANTI_PATTERNS`**: `frozenset({"json_validation", "math_equation", "regex_extraction"})`.
- **`choose_evaluation_method(...) -> str`**:
  1. If `task_kind in DETERMINISTIC_ANTI_PATTERNS` or `not deterministic_checks_exhausted` -> `"deterministic_checks"`.
  2. Else if `long_term_prod_monitoring` -> `"autorater"`.
  3. Else if `not scale_justifies_rubric` -> `"one_time_evaluation"`.
  4. Else if `not can_afford_human` -> `"autorater"`.
  5. Else if `human_timeline_feasible` -> `"human_computation"`, otherwise `"autorater"`.

### 4.2 Data Models & Temperature Guardrails
- **`CandidateOutput`** *(frozen dataclass)*:
  - `text: str`
  - `model_family: str`
  - `base_quality: float` (expected `[0..1]`)
- **`JudgeConfig`** *(frozen dataclass)*:
  - `judge_families: tuple[str, ...] = ("gemini", "claude", "gpt")`
  - `temperature: float = 0.7`
  - `use_position_swap: bool = True`
  - `verbosity_penalty_per_excess_word: float = 0.015`
  - `target_concise_words: int = 12`
  - `self_preference_boost: float = 0.12`
  - **Invariants (`__post_init__`)**: Raises `ValueError` if `temperature <= 0.0` or `not judge_families`.

### 4.3 Bias-Mitigated Pairwise Judge (`BiasMitigatedAutorater`)
- **`_raw_judge_score(...) -> float`**:
  - Computes `word_count = len(candidate.text.split())`.
  - Models intrinsic verbosity bias as `min(0.25, 0.006 * max(0, word_count - target_concise_words))`.
  - Adds `self_preference_boost` when `judge_family == candidate.model_family`.
  - Subtracts `verbosity_penalty_per_excess_word * max(0, word_count - target_concise_words)` when `apply_verbosity_mitigation` is `True`.
  - Returns `candidate.base_quality + slot_bias + verbosity_bias + family_bias - penalty`.
- **`compare_pairwise(output_a, output_b, *, slot1_bias=0.15) -> dict[str, Any]`**:
  - Evaluates orderings `("AB", "BA")` when `use_position_swap` is `True`, or `("AB",)` otherwise.
  - Across `judge_families`, votes `"A"`, `"B"`, or `"TIE"` (scores within `1e-6`), then computes majority `order_winners[order]`.
  - With position swapping enabled: `position_bias_detected` is `True` when `win_ab != win_ba` and neither is `"TIE"`, and `final_winner` becomes `"TIE"` unless both orderings agree.
  - Returns `{"final_winner": str, "order_winners": dict[str, str], "position_bias_detected": bool}`.

### 4.4 Five-Step Human-Autorater Calibration (`run_calibration_workflow`)
- Inputs: `dataset_ids`, `human_agreement_score`, `human_consensus`, `autorater_predictions`, `min_human_agreement=0.70`, `min_autorater_alignment=0.75`.
- Validates that `dataset_ids`, `human_consensus`, and `autorater_predictions` are non-empty and equal in length (otherwise raises `ValueError`).
- **Step 2 Gate**: If `human_agreement_score < min_human_agreement`, returns `{"stage_blocked": "step_2_human_rubric_agreement", "approved_for_scale": False, "alignment_rate": None, "recommended_action": "refine_rubric_with_human_annotators"}`.
- **Step 4 Alignment Check**: Computes `alignment = round(matches / len(dataset_ids), 4)` and `disagreed_item_ids`. Approves when `alignment >= min_autorater_alignment`, returning `"deploy_calibrated_autorater"` or `"restrict_autorater_scope_or_hill_climb"`.

### 4.5 Self-Consistency Fallback (`evaluate_self_consistency`)
- Inputs: `repeated_runs_per_item: list[list[str]]`, `temperature: float`, `min_consistency_rate: float = 0.75`.
- **Invariants**: Raises `ValueError` if `temperature <= 0.0`, if `repeated_runs_per_item` is empty, or if any item does not have `5 <= len(runs) <= 10`.
- Computes per-item modal consistency `top_count / len(runs)` (rounded to 4 decimals), flags any index `< min_consistency_rate` in `unstable_item_indices`, and returns `{"avg_consistency_rate": float, "rubric_consistent": bool, "unstable_item_indices": list[int]}`.

## 5. Gherkin Scenarios

```gherkin
Feature: Autorater Decision Routing, Bias Mitigation, Calibration, and Self-Consistency

  Scenario: Choosing the right evaluation method via the 5-step decision tree
    Given candidate workloads ranging from JSON schema checks to live production drift monitoring
    When choose_evaluation_method evaluates deterministic availability, prod monitoring, scale, budget, and timeline
    Then JSON checks route to "deterministic_checks" and anti-pattern tasks reject autoraters
    And affordable slow-unbounded production tasks route cleanly to "autorater"

  Scenario: Mitigating position bias through bidirectional position swapping
    Given a pairwise judge that systematically picks slot 1 regardless of quality
    When evaluating output A vs output B using both (A, B) and (B, A) orderings
    Then position swap detects the order flip and neutralizes the bias into a fair tie instead of false preference

  Scenario: Countering verbosity bias and self-preference bias via penalties and multi-model panels
    Given a bloated verbose fluff response vs a concise accurate response, plus sibling model preference
    When verbosity_penalty_weight and multi-model family voting are active
    Then concise accuracy wins over bloated fluff and panel majority overrides single-family self-preference

  Scenario: Enforcing 5-step human-autorater calibration and blocking temperature=0
    Given a JudgeConfig with temperature=0.0
    Then validation raises ValueError protecting alignment and self-consistency accuracy
    When human annotators have low agreement on the rubric OR autorater alignment misses target
    Then calibration rejects deployment until human agreement and alignment thresholds pass

  Scenario: Running 5-to-10x self-consistency checks when human baselines are unavailable
    Given an autorater executing 6 repeated default-temperature evaluations on a fixed sample set
    When repeated ratings stabilize cleanly above min_consistency
    Then self-consistency approves the rubric whereas unstable variance flags rubric ambiguity
```
