# Evaluation Plan Blueprint & Goal Translation

An **evaluation plan** bridges business stakeholders and engineers—preventing ad-hoc testing from drifting under non-determinism, ragged capability edges, and missing single oracles.

## 1. Five Sections of a Complete Evaluation Plan
1. **Metadata & governance**: System/candidate versions (`v1.2` -> `v1.3`), architecture (`ReAct` + deterministic fallback), users, risk tier, regression triggers.
2. **Dimensions & pass criteria** *(example returns bot)*: `>= 92%` overall + zero P0s; deterministic `>= 98%`; semantic `>= 95%`; refund MAE `< $0.50`; escalation `>= 90%`; tone `>= 4.5/5`; safety/policy `100%`; latency `< 2.0s`.
3. **Stratified test suites** *(1,200 cases)*: **60%** standard user journeys (`720`), **25%** multi-turn shift simulations (`300`), **15%** adversarial & edge cases (`180`).
4. **Harness & observability**: Runner (Promptfoo / DeepEval / internal), calibrated Gemini autoraters + SME spot-checks, Cloud Logging / BigQuery / OpenTelemetry trajectories.
5. **Deployment sign-off gates**: Checklist covering P0 blockers, thresholds, simulation verification, critical policies, and formal PO + Lead AI Engineer approval.

## 2. Three-Step Goal Translation Hierarchy
| 1. Organizational KPI | 2. System Goal | 3. Technical Metrics & Rubrics |
|---|---|---|
| Resolve 30% of returns within 2 hours | Resolve high % end-to-end without human rep | Return correctness, refund absolute error, tool lookup accuracy |
| Keep CSAT > 4.5 / 5 | Polite, efficient support across primary languages | Tone rubric, helpfulness rubric, low turns to resolution |
