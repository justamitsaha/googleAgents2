# Stakeholder Reporting, `pass^k`, & Agency Models

## 1. Communicating Progress in Business Terms
- Translate metric gains into business outcomes *(time/cost saved vs historical human baseline)*.
- **KPI projection**: Calibrate offline metrics against past CSAT surveys to project live impact.
- **Distributions, ranges & std-dev**: Never rely solely on simple averages that hide tail failures.
- **`pass^k` reliability**: Run each scenario *k* times and require passing **all *k* attempts** to surface flaky intermittent failures masked by single-run pass averages.
- **Operating cost projections**: Include token/API/compute cost alongside value so ROI is explicit.

## 2. Adapting Plan Focus by Agency Model
- **Automated** *(no human intervention)*: Emphasize strict guardrails, heavy regressions, safety, and strict **`pass^k`** stability.
- **Human-in-the-loop (HITL)** *(human approves recommendations)*: Prioritize collaboration speed *(time-to-decision)*, UX, and human correction rates.
- **Human-on-the-loop (HOTL)** *(human audits/overrides autonomous runs)*: Prioritize escalation precision/recall, trigger calibration, and random sample audits of non-escalated actions.
