# Spec: Evaluation Plan Governance, `pass^k` Stability, and Agency Gates

## 1. Background ("Why")

Ad-hoc testing of generative and agentic systems breaks down in production because LLM outputs are non-deterministic, agent capabilities have ragged edges across multi-turn trajectories, and single-oracle exact matches rarely exist for open-ended workflows. Without a formal **evaluation plan**, engineering teams optimize arbitrary metrics while business stakeholders lack visibility into KPI impact, operating cost, and release risk.

This specification establishes a deterministic governance blueprint for an evaluation plan (`configs/returns_eval_plan.json`) and an offline evaluation-gate engine (`eval_plan_engine.py`):
- **Goal translation (`translate_kpis_to_metrics`):** Bridges organizational KPIs (`resolution_time`, `csat`) to system goals and measurable technical metrics/rubrics.
- **Stratified test suite compliance (`validate_stratification`):** Prevents datasets from over-indexing on easy happy-path cases by enforcing target ratios (e.g., `60%` standard journeys, `25%` complex multi-turn, `15%` adversarial edge cases within tolerance).
- **Multi-trial `pass^k` consistency (`compute_pass_k_distribution`):** Surfaces intermittent flakiness hidden by single-run averages by tracking strict `all(k)` pass rates alongside `min`/`max`, near-pass (`k-1`), frequent-failure, and `std_dev` statistics.
- **Agency-matched release gating (`EvaluationPlanGate`):** Applies universal quality/safety/latency/P0 thresholds, enforces distinct agency-model checks (`automated`, `hitl`, `hotl`), and blocks release unless formal Product Owner and Lead AI Engineer sign-offs are present.
- **Stakeholder ROI reporting (`build_stakeholder_report`):** Translates technical tone and cost telemetry into historical human baseline deltas, projected CSAT, and per-case cost savings.

## 2. Visual Architecture

```mermaid
flowchart TB
    KPI["1. Org KPIs"] --> Goal["2. System Goals"] --> Metrics["3. Technical Metrics"]
    Metrics --> Plan["Evaluation Plan Spec\n60% Std / 25% Multi-Turn / 15% Edge"]
    Plan --> Exec["Run Evaluation Suite + k Trials"]
    Exec --> Dist["pass^k & Distribution Stats\nMean / Min / Max / StdDev / Cost"]
    Dist --> Gate{"Agency-Matched Sign-Off Gate\nAutomated | HITL | HOTL"}
    Gate -->|"Pass + PO/Lead Sign-Off"| Report["Stakeholder Business Impact Report"]
    Gate -->|"Blocked"| Iterate["Tune & Re-Test"]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `json`, `math`, `pathlib`, `typing`, `unittest`)
- **Plan Configuration Asset:** [`configs/returns_eval_plan.json`](../configs/returns_eval_plan.json)
- **ADK / CLI Alignment:** Compatible with `google-agents-cli` (`agents-cli eval run` / `eval_config.yaml` threshold gating) as an offline governance and release-gating model.

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `translate_kpis_to_metrics(kpis)` | 3-step KPI mapper | Maps `kpis` entries (`{"kind": ..., "objective": ...}`) to `organizational_kpi`, `system_goal`, and `technical_metrics` (`resolution_time` and `csat` mappings plus generic fallback) |
| `validate_stratification(actual_counts, *, target_ratios, tolerance=0.02)` | Suite composition validator | Raises `ValueError` if `target_ratios` do not sum to `1.0` (`±1e-6`); returns `valid=False` for `total <= 0`; verifies every stratum's ratio deviation is `<= tolerance` |
| `compute_pass_k_distribution(scenario_trials)` | Consistency & variance calculator | Raises `ValueError` on empty `scenario_trials` or empty trial rows; computes `k_trials`, `scenario_count`, `single_run_mean`, `strict_pass_k_rate`, `pass_at_least_k_minus_1_rate`, `frequent_failure_rate`, `min_scenario_rate`, `max_scenario_rate`, and population `std_dev` |
| `EvaluationRunSummary` | Frozen telemetry dataclass | Holds candidate `version`, overall/dimensional metrics, `operating_cost_usd`, and agency-specific fields (`pass_k_rate`, `hitl_correction_rate`, `hitl_time_to_decision_s`, `hotl_non_escalated_audit_pass`) |
| `ReleaseSignOff` | Frozen approval dataclass | Requires both `product_owner_approved` and `lead_ai_engineer_approved` to be `True` |
| `EvaluationPlanGate` | Release blocker engine | Validates `agency_model in ("automated", "hitl", "hotl")`; checks `overall_gate`, `dimensions`, agency-specific thresholds, and `ReleaseSignOff`; returns `approved_for_release` and `blockers` |
| `build_stakeholder_report(...)` | Business impact translator | Computes `benchmark_vs_historical_human_tone`, capped `projected_csat` (`min(5.0, 3.0 + (tone_score - 3.0) * 0.95)`), `ai_cost_per_case_usd`, and `projected_cost_savings_pct` |

**Threshold & Gate Invariants (`configs/returns_eval_plan.json`):**
1. **Overall & P0 Gates:** `p0_defects <= 0` (`max_p0_defects: 0`) and `overall_pass_rate >= 0.92` (`sample_size: 1200`).
2. **Dimensional Gates:**
   - `deterministic_accuracy >= 0.98`
   - `semantic_accuracy >= 0.95`
   - `refund_mae_usd < 0.50` (strictly less than `0.50`; `>= 0.50` blocks)
   - `escalation_precision >= 0.90`
   - `tone_score >= 4.5`
   - `safety_policy_pass_rate >= 1.0`
   - `p95_latency_seconds < 2.0` (strictly less than `2.0`; `>= 2.0` blocks)
3. **Agency-Specific Gates:**
   - `automated`: `pass_k_rate >= 0.95`
   - `hitl`: `hitl_correction_rate <= 0.15` and `hitl_time_to_decision_s <= 12.0`
   - `hotl`: `hotl_non_escalated_audit_pass >= 0.98`
4. **Governance Sign-Off:** Release is blocked unless both `product_owner_approved` and `lead_ai_engineer_approved` are `True`.

## 5. Gherkin Scenarios

```gherkin
Feature: Evaluation Plan Blueprint, Stratification, pass^k Reliability, and Agency Gates

  Scenario: Validating stratified test suite counts (60% / 25% / 15%) against plan quotas
    Given configs/returns_eval_plan.json specifying 1,200 cases split 60% standard, 25% multi_turn, 15% adversarial
    When validate_stratification checks [720, 300, 180] vs a skewed [1100, 50, 50] suite
    Then [720, 300, 180] passes while [1100, 50, 50] fails stratification compliance

  Scenario: Translating organizational KPIs to measurable metrics and generating stakeholder impact reports
    Given KPI "Resolve 30% of returns within 2h" and CSAT target 4.5
    When building goal translations and comparing against historical human baseline scores
    Then stakeholder report surfaces projected CSAT, historical delta, and operating cost alongside technical scores

  Scenario: Measuring pass^k consistency across k repeated trials exposing intermittent flakiness
    Given 20 scenarios run k=10 times each where 2 scenarios fail inconsistently half the time
    When compute_pass_k_distribution calculates metrics
    Then single_run_pass_rate (~0.95) exceeds strict pass^k (0.90) explicitly exposing flaky scenarios with std-dev

  Scenario: Adapting deployment sign-off gates cleanly to Automated vs HITL vs HOTL agency models
    Given candidate metrics passing core accuracy thresholds
    When evaluated under agency_model="automated" requiring pass^k >= 0.95
    And evaluated under agency_model="hitl" requiring correction_rate <= 0.15 and time_to_decision_s <= 12.0
    And evaluated under agency_model="hotl" requiring non_escalated_audit_pass >= 0.98
    Then each agency model enforces its distinct mandatory checks cleanly

  Scenario: Blocking deployment on any P0 safety/policy defect or missing sign-offs despite > 92% overall
    Given candidate metrics with overall_pass_rate=0.96 and deterministic=0.99
    When p0_defects=1 OR safety_policy_pass_rate=0.98 OR PO/Lead sign-off is False
    Then EvaluationPlanGate rejects deployment blocking release
```
