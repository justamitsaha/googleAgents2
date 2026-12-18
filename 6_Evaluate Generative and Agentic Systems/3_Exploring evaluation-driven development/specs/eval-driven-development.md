# Spec: Evaluation-Driven Development Lifecycle

## 1. Background ("Why")

Unlike traditional deterministic software where binary pass/fail unit tests suffice, probabilistic generative and agentic systems exhibit non-deterministic reasoning, multi-turn tool orchestration, and open-ended responses. Without a disciplined **Evaluation-Driven Development (EDD)** lifecycle, teams fall into two opposite traps:

- **Over-engineering evaluations too early:** Building heavy golden datasets and LLM-as-a-judge pipelines before validating basic model feasibility slows early architecture exploration.
- **Relying on informal "vibe checks" too late:** Shipping prompt or routing tweaks based on ad-hoc spot checks silently introduces regressions in edge cases, human-handoff routing, or safety guardrails.

To prevent both failure modes, evaluation must be **continuous, quantitative, and stage-appropriate**:

1. Business outcomes (KPIs) are translated into measurable technical metrics *before* setting arbitrary numeric cutoffs.
2. Deterministic safety and policy **guardrails** sit outside LLM subjectivity as a hard **100% pass** pre-launch requirement—a small helpfulness gain must never compensate for a guardrail failure.
3. Every post-baseline change is measured as a **relative delta** (hill climbing) against the baseline to prevent silent regressions.
4. Post-launch production telemetry remains lightweight (tracking human override rates and sampled audits) and closes the loop by feeding newly discovered failures back into the offline golden dataset without duplicates.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    S1["1. Organizational Goals & KPIs"] --> S2["2. Map KPIs to Measurable Agent Metrics"]
    S2 --> S3["3. Design & Build: HITL vs Auto + Subagents + Vibe Checks"]
    S3 --> S4["4. Evaluate Pre-Launch Gate: Baseline + 100% Guardrails + Simulation"]
    S4 -->|Fail Gate| S5["5. Optimize & Hill Climb: Measure Deltas vs Baseline"]
    S5 --> S4
    S4 -->|Pass Gate + A/B CSAT| S6["6. Deploy & Monitor: Online Correction Telemetry + Sampled Audits"]
    S6 -->|Failure-Loop Feed| Golden[("Offline Golden Dataset")] -.-> S4
```

---

## 3. Pinned Versions & Dependencies

This lesson's offline reference implementation models the EDD lifecycle using Python's standard library so all unit tests and walkthrough demos run deterministically with zero external network calls or API credentials.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `dataclasses`, `json`, `pathlib`, `unittest`, and PEP 604 union syntax `float | None`).
- **External Runtime Dependencies:** None (offline standard-library simulation).
- **Course Ecosystem Alignment (for live ADK / `agents-cli` projects):** `google-adk` (ADK 2.0 conventions) and `google-agents-cli` (`agents-cli eval run`, `eval_config.yaml`, `datasets/*.json`).

---

## 4. Technical Design

### 4.1 Configuration Contract (`configs/prelaunch_plan.json`)

- `organizational_kpi`:
  - `goal_name` (`str`): Business outcome description.
  - `target_csat` (`float`): Target customer satisfaction score (`4.5`).
  - `target_auto_resolve_rate` (`float`): Target automated resolution ratio (`0.30`).
- `thresholds`:
  - `min_return_f1` (`float`): `0.90`
  - `max_refund_mae` (`float`): `0.50`
  - `min_handoff_precision` (`float`): `0.90`
  - `min_helpfulness_score` (`float`): `4.2`
  - `required_guardrail_pass_rate` (`float`): `1.0`
- `monitoring`:
  - `max_agent_correction_rate` (`float`): `0.15`

### 4.2 Module Contracts & Invariants (`edd_lifecycle.py`)

1. **Stage 1 & 2 — KPI Mapping (`KpiGoal`, `CapabilityMetricSpec`, `build_kpi_capability_plan`):**
   - `KpiGoal(goal_name, target_csat, target_auto_resolve_rate)` is a frozen dataclass capturing organizational objectives.
   - `CapabilityMetricSpec(metric_name, eval_scope, evaluator_type)` defines whether a metric is `"component"` or `"system"` scoped and evaluated via `"autorater"`, `"heuristic"`, or `"guardrail_suite"`.
   - `build_kpi_capability_plan(kpi)` maps `KpiGoal` to five capability specs: `return_f1`, `refund_mae`, `handoff_precision`, `helpfulness_score`, and `guardrail_pass_rate`, returning `{"organizational_kpi": str, "mapped_metrics": list[str], "specs": tuple[CapabilityMetricSpec, ...]}`.

2. **Lifecycle Evaluator Strategy (`recommended_evaluator_strategy(phase)`):**
   - Accepts `"design"`, `"evaluate"`, `"optimize"`, or `"deploy_monitor"` (raises `ValueError` for unknown phases).
   - Enforces the weight and scope shift across phases:
     - `"design"`: `mode="vibe_check"`, `granularity="component"`, `execution="ad_hoc_manual"`, `heavy_llm_judge_per_event=False`
     - `"evaluate"`: `mode="offline_simulation_and_rubric"`, `granularity="system"`, `execution="sandbox_offline"`, `heavy_llm_judge_per_event=True`
     - `"optimize"`: `mode="hill_climb_regression_diff"`, `granularity="system"`, `execution="automated_golden_runner"`, `heavy_llm_judge_per_event=True`
     - `"deploy_monitor"`: `mode="online_lightweight_telemetry"`, `granularity="system"`, `execution="live_logs_plus_sampled_audits"`, `heavy_llm_judge_per_event=False`

3. **Stage 4 — Pre-Launch Gate (`EvaluationRunMetrics`, `GateOutcome`, `PreLaunchGate`):**
   - `EvaluationRunMetrics.guardrail_pass_rate` computes `round(passed_guardrails / total_guardrails, 4)` when `total_guardrails > 0`, else `0.0`.
   - `PreLaunchGate.evaluate(run)` checks all five thresholds and appends descriptive strings to `blockers` on failure:
     - `run.guardrail_pass_rate < req_guardrail` (default `1.0`)
     - `run.return_f1 < thresholds["min_return_f1"]`
     - `run.refund_mae > thresholds["max_refund_mae"]`
     - `run.handoff_precision < thresholds["min_handoff_precision"]`
     - `run.helpfulness_score < thresholds["min_helpfulness_score"]`
   - `ready_for_launch` is `True` if and only if `blockers` is empty.

4. **Stage 5 — Hill Climbing (`compare_hill_climb(baseline, candidate)`):**
   - Computes rounded 4-decimal deltas (`candidate - baseline`) for `return_f1_delta`, `refund_mae_delta` (negative is better), `handoff_precision_delta`, `helpfulness_delta`, and `guardrail_delta`.
   - Flags regressions when any of the following hold:
     - `candidate.guardrail_pass_rate < baseline.guardrail_pass_rate` or `candidate.guardrail_pass_rate < 1.0` -> `"guardrail_pass_rate"`
     - `candidate.return_f1 < baseline.return_f1` -> `"return_f1"`
     - `candidate.refund_mae > baseline.refund_mae` -> `"refund_mae"`
     - `candidate.handoff_precision < baseline.handoff_precision` -> `"handoff_precision"`
   - `accepted_hill_climb` is `True` if and only if `regressions` is empty.

5. **Stage 6 — Production Monitoring & Golden Feedback Loop (`ProductionInteractionLog`, `ProductionMonitor`):**
   - `ProductionMonitor(max_correction_rate=0.15)` defaults to a `0.15` override ceiling.
   - `analyze_telemetry(logs)` returns `agent_correction_rate = 0.0` and `re_evaluate_alert = False` when `logs` is empty; otherwise computes `rate = round(overrides / len(logs), 4)` where `overrides` counts `rep_overrode_bot is True`.
   - `re_evaluate_alert` triggers strictly on `rate > self.max_correction_rate`.
   - `candidate_failures` collects `{"id": interaction_id, "prompt_summary": prompt_summary}` for every log where `rep_overrode_bot` or `low_csat_or_escalated` is `True`.
   - `feed_failures_to_golden_set(golden_dataset, candidate_failures)` appends new failure records in-place while deduplicating by `"id"`, returning the count of newly added records.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Six-Stage Evaluation-Driven Development and Feedback Loops

  Scenario: Translating organizational KPIs into measurable technical capabilities
    Given an e-commerce KPI ("auto_resolve_30pct_in_2h", target CSAT >= 4.5)
    When mapped through build_kpi_capability_plan
    Then measurable capabilities cover return_f1, refund_mae, handoff_precision, and helpfulness_score

  Scenario: Baseline evaluation enforces 100% guardrail pass and metric thresholds at Pre-Launch Gate
    Given configs/prelaunch_plan.json thresholds requiring 100% guardrail pass and handoff_precision >= 0.90
    When baseline evaluation records guardrail pass 1.0 but handoff_precision = 0.72
    Then PreLaunchGate rejects launch and identifies handoff_precision as the failing blocker

  Scenario: Hill-climbing measures positive deltas while rejecting guardrail regressions
    Given baseline_v1 failing handoff_precision and candidate_v2 fixing routing triggers to handoff_precision = 0.93
    When compare_hill_climb runs with zero guardrail regressions
    Then candidate_v2 passes PreLaunchGate with positive handoff delta
    When candidate_v3 raises helpfulness slightly but drops guardrail pass below 1.0
    Then hill climber rejects candidate_v3 due to regression

  Scenario: Production telemetry detects agent correction spikes and feeds failures into golden set
    Given production interaction logs where human reps override 4 out of 10 chatbot determinations
    When ProductionMonitor computes agent_correction_rate against alert threshold 0.15
    Then a drift alert fires and unique failed logs are appended to the offline golden dataset without duplicates

  Scenario: Lifecycle phase selects appropriate evaluator weight (lightweight vs heavy judge)
    Given lifecycle stages ("design", "evaluate", "deploy_monitor")
    When querying recommended evaluator mode
    Then "design" uses fast vibe checks, "evaluate" permits offline full LLM-as-a-judge, and "deploy_monitor" enforces lightweight online telemetry
```
