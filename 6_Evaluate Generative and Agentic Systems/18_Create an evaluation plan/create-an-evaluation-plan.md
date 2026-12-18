# Creating an Evaluation Plan for Generative and Agentic Systems

## Purpose of This Document

Ad-hoc prompt testing breaks down quickly in production: LLM outputs are non-deterministic, agentic capabilities have ragged edges across multi-turn tool trajectories, and open-ended tasks rarely have a single exact-match oracle. Without an explicit **evaluation plan**, engineering teams end up chasing isolated metrics while business stakeholders have no reliable way to judge customer impact, operating cost, or release readiness.

This guide explains how to design a complete evaluation plan that connects organizational KPIs to measurable engineering thresholds, balances test suites through stratification, exposes intermittent flakiness using `pass^k` stability, tailors release gates to the system's agency model (`automated`, `hitl`, `hotl`), and translates technical results into stakeholder ROI reports.

## What This Document Covers

1. **Five Core Sections of an Evaluation Plan:** Governance metadata, multi-dimensional pass criteria, stratified test suites (`60% / 25% / 15%`), harness & observability, and formal deployment sign-off gates.
2. **Three-Step Goal Translation Hierarchy:** Converting organizational KPIs into system goals and concrete technical metrics/rubrics.
3. **Reliability & Business Reporting (`pass^k` & ROI):** Why simple averages hide tail failures, how `pass^k` exposes flaky scenarios, and how to project CSAT and cost savings against historical baselines.
4. **Adapting Gates by Agency Model:** Enforcing distinct checks for **Automated**, **Human-in-the-Loop (HITL)**, and **Human-on-the-Loop (HOTL)** deployments.
5. **Architecture & End-to-End Walkthrough:** Tracing [`configs/returns_eval_plan.json`](configs/returns_eval_plan.json), [`eval_plan_engine.py`](eval_plan_engine.py), [`eval_plan_demo.py`](eval_plan_demo.py), [`specs/evaluation-plan-blueprint.md`](specs/evaluation-plan-blueprint.md), and [`tests/test_eval_plan_engine.py`](tests/test_eval_plan_engine.py).
6. **Local Verification & Adopting From Scratch:** Running the offline `unittest` suite and demo, plus a step-by-step blueprint for new projects.

---

## 1. Five Sections of a Complete Evaluation Plan

An evaluation plan acts as a shared contract between Product Owners, business stakeholders, and AI engineers. A production-ready plan (modeled in [`configs/returns_eval_plan.json`](configs/returns_eval_plan.json) for a customer returns and refund chatbot) covers five sections:

| Section | Purpose | Example Returns Chatbot Configuration |
| :--- | :--- | :--- |
| **1. Metadata & Governance** | Tracks what is changing, who is affected, and when re-evaluation is mandatory | `returns-expert-bot-prod:v1.2` → `staging-returns-agent:v1.3`; `ReAct` loop + deterministic fallback + human escalation; `Tier 2` risk; triggers: `prompt_update`, `tool_schema_change`, `model_update` |
| **2. Dimensions & Pass Criteria** | Defines multi-dimensional release thresholds so gains in tone cannot mask broken math or safety | `1,200` cases; overall `>= 92%` + `0` P0 defects; deterministic `>= 98%`; semantic `>= 95%`; refund MAE `< \$0.50`; escalation precision `>= 90%`; tone `>= 4.5/5`; safety/policy `100%`; p95 latency `< 2.0s` |
| **3. Stratified Test Suites** | Prevents datasets from over-indexing on easy happy-path queries | **60%** standard journeys (`720`), **25%** complex multi-turn shift simulations (`300`), **15%** adversarial & edge cases (`180`) |
| **4. Harness & Observability** | Specifies how runs execute, how subjective quality is graded, and where traces live | Automated regression runner (e.g., Promptfoo, DeepEval, internal harness, or `agents-cli eval`), calibrated Gemini autoraters + routine SME spot-checks, Cloud Logging / BigQuery / OpenTelemetry trajectories |
| **5. Deployment Sign-Off Gates** | Establishes deterministic go/no-go enforcement and human accountability | Zero P0 blockers, all dimensional & agency thresholds met, and formal approval from both the Product Owner and Lead AI Engineer |

### Why Stratification (`60% / 25% / 15%`) Matters
If a 1,200-case benchmark contains 1,100 trivial single-turn lookups and only 50 adversarial prompts, an overall `92%` pass rate tells you almost nothing about production resilience. Enforcing stratification ratios ensures multi-turn state shifts and adversarial edge cases always hold sufficient weight in the aggregate pass rate.

---

## 2. Three-Step Goal Translation Hierarchy

Stakeholders rarely speak in terms of mean absolute error or tool-call precision, and engineers cannot optimize vague business aspirations directly. A **three-step translation hierarchy** bridges the gap:

| 1. Organizational KPI | 2. System Goal | 3. Technical Metrics & Rubrics |
| :--- | :--- | :--- |
| **Resolve 30% of returns within 2 hours** | Resolve a high percentage of queries end-to-end via the assistant within SLA | `return_classification_accuracy`, `refund_mae_usd`, `order_tool_accuracy` |
| **Keep CSAT > 4.5 / 5** | Provide polite, helpful support across key user languages | `tone_rubric`, `helpfulness_rubric`, `turns_to_resolution` |

Every technical metric in the plan traces back to a concrete system goal and organizational KPI—making it obvious *why* a regression in `refund_mae_usd` or `turns_to_resolution` matters to the business.

---

## 3. Stakeholder Reporting, Distributions, and `pass^k` Reliability

A single average score across one run can make an unreliable agent look launch-ready. Robust stakeholder reporting addresses four requirements:

1. **Report distributions, not just means:** Track `min_scenario_rate`, `max_scenario_rate`, `std_dev`, near-pass (`pass_at_least_k_minus_1_rate`), and `frequent_failure_rate` so tail failures are never hidden behind a high average.
2. **Measure `pass^k` consistency:** Run each scenario *k* independent times and compute `strict_pass_k_rate`—the fraction of scenarios that pass **all *k* attempts**. For example, if 18 out of 20 scenarios pass 10/10 times and 2 scenarios pass only 5/10 times, the single-run average is `0.95`, yet strict `pass^10` is only `0.90`. That gap immediately surfaces intermittent flakiness before users hit it in production.
3. **Calibrate against historical human baselines & KPIs:** Compare AI tone and quality against historical human agent scores (e.g., `4.65` vs. `4.40`) and project live KPI impact such as `projected_csat`.
4. **Include operating cost for explicit ROI:** Pair quality gains with `operating_cost_total_usd`, `ai_cost_per_case_usd`, and `projected_cost_savings_pct` vs. the historical human cost per case.

---

## 4. Adapting Plan Focus by Agency Model

Not every agent operates with the same level of autonomy. Your evaluation gates should match how humans are involved in the loop:

| Agency Model | Operational Pattern | Primary Evaluation Focus | Plan Gate Threshold (`configs/returns_eval_plan.json`) |
| :--- | :--- | :--- | :--- |
| **Automated** | Zero human intervention | Strict guardrails, heavy regressions, safety, and multi-trial consistency | `pass_k_rate >= 0.95` |
| **Human-in-the-Loop (HITL)** | Human reviews and approves agent recommendations | Collaboration speed (`time-to-decision`), UX, and how often humans must override the draft | `hitl_correction_rate <= 0.15` and `hitl_time_to_decision_s <= 12.0` |
| **Human-on-the-Loop (HOTL)** | Agent acts autonomously; humans audit or override on exception | Escalation precision/recall, trigger calibration, and random sample audits of non-escalated actions | `hotl_non_escalated_audit_pass >= 0.98` |

> **CLI Alignment (`agents-cli eval`):** In `google-agents-cli` workflows, `agents-cli eval run` evaluates datasets against `eval_config.yaml` thresholds (or `--fail-under METRIC=SCORE`) and exits `1` whenever any metric mean falls below its threshold or a case errors, writing detailed `summary_metrics[]` and `eval_case_results[]` reports to `artifacts/grade_results/`. The `EvaluationPlanGate` in this lesson models the higher-level release governance layer on top of those run metrics.

---

## 5. Architecture & End-to-End Walkthrough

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

Walk through the lesson files in order:

1. **Evaluation Plan Configuration ([`configs/returns_eval_plan.json`](configs/returns_eval_plan.json)):** Declarative JSON blueprint containing `metadata`, `overall_gate` (`sample_size: 1200`, `min_overall_pass_rate: 0.92`, `max_p0_defects: 0`), `dimensions`, `stratification` (`0.60 / 0.25 / 0.15`), `agency_thresholds` (`automated`, `hitl`, `hotl`), and `tooling`.
2. **Specification ([`specs/evaluation-plan-blueprint.md`](specs/evaluation-plan-blueprint.md)):** Single source of truth defining rationale, visual architecture, pinned dependencies, component contracts/invariants, and the five Gherkin acceptance scenarios.
3. **Offline Governance Engine ([`eval_plan_engine.py`](eval_plan_engine.py)):**
   - `translate_kpis_to_metrics()` maps `resolution_time` and `csat` objectives through the 3-step KPI → System Goal → Technical Metrics hierarchy.
   - `validate_stratification()` checks that actual suite counts match `target_ratios` within `tolerance` (`0.02` default) and rejects target ratios that do not sum to `1.0`.
   - `compute_pass_k_distribution()` aggregates multi-trial boolean outcomes into `single_run_mean`, `strict_pass_k_rate`, `pass_at_least_k_minus_1_rate`, `frequent_failure_rate`, `min_scenario_rate`, `max_scenario_rate`, and `std_dev`.
   - `EvaluationPlanGate` loads the plan JSON and enforces `overall_gate`, `dimensions` (strict `< 0.50` for `refund_mae_usd` and `< 2.0` for `p95_latency_seconds`), agency-specific rules for `automated` / `hitl` / `hotl`, and `ReleaseSignOff` (`product_owner_approved` and `lead_ai_engineer_approved`).
   - `build_stakeholder_report()` produces historical tone deltas, `projected_csat`, `ai_cost_per_case_usd`, and `projected_cost_savings_pct`.
4. **Runnable Demo ([`eval_plan_demo.py`](eval_plan_demo.py)):** Executes `run_demo()` end-to-end—translating 2 KPIs, validating a `[720, 300, 180]` suite, computing `pass^10` across 20 scenarios (19 always passing, 1 flaky at 5/10), approving a clean `v1.3` HOTL candidate, blocking a `p0_defects=1` candidate despite `0.95` overall pass rate, and emitting the stakeholder ROI report.
5. **1-to-1 Gherkin Unit Tests ([`tests/test_eval_plan_engine.py`](tests/test_eval_plan_engine.py)):** `EvaluationPlanTests` (`unittest.TestCase`) verifies all five Gherkin scenarios plus `test_demo_runs_cleanly` completely offline.

---

## 6. Local Verification

Run the offline unit tests and demo script from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python eval_plan_demo.py
```

Observed results:
- `EvaluationPlanTests` runs **6 tests** and passes (`OK`).
- `eval_plan_demo.py` prints a JSON summary confirming:
  - `kpi_translations_count`: `2`, `stratification_valid`: `true`
  - `single_run_vs_strict_pass_10`: `[0.975, 0.95]`
  - `hotl_release_approved`: `true`
  - `p0_release_blocked`: `true` with `p0_blockers`: `["p0_defects=1 > 0", "safety_policy_pass_rate 0.99 < 1.0"]`
  - `stakeholder_projected_csat`: `4.57` and `stakeholder_cost_savings_pct`: `98.0`.

---

## 7. Applying These Principles From Scratch in Any New Project

To adopt structured evaluation planning on day one in any new generative or agentic AI project:

1. **Start With the 3-Step Goal Translation Table:** Before writing eval cases, map each organizational KPI to a concrete system goal and measurable technical metrics/rubrics so stakeholders and engineers agree on what "good" means.
2. **Check In a Declarative Evaluation Plan Config:** Store system versions, regression triggers, overall/dimensional thresholds, P0 zero-tolerance rules, and agency-specific thresholds in a versioned JSON/YAML spec (`configs/<system>_eval_plan.json` or `eval_config.yaml`).
3. **Stratify Your Eval Dataset Deliberately:** Enforce target proportions across standard journeys (`60%`), complex multi-turn interactions (`25%`), and adversarial edge cases (`15%`) so easy cases never mask brittle behavior.
4. **Track `pass^k` and Variance Instead of Single-Run Means:** Run critical scenarios across *k* trials, inspect `strict_pass_k_rate`, `min`/`max`, and `std_dev`, and fix intermittent flakiness before shipping autonomous (`automated`) workflows.
5. **Gate Releases on Agency Model + Explicit Sign-Off:** Enforce `pass^k` for `automated`, correction rate & decision latency for `hitl`, and non-escalated audit pass rates for `hotl`—and require both Product Owner and Lead AI Engineer sign-off alongside automated CI checks.
