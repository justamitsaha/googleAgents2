# Six-Stage Evaluation-Driven Development (EDD) Lifecycle

Unlike deterministic pass/fail unit tests, probabilistic gen AI systems use continuous quantitative evaluation across six stages:

1. **Organizational goals**: Set business outcomes & KPIs *(e.g., auto-resolve 30% of returns within 2h; maintain CSAT >= 4.5/5)*.
2. **Map KPIs to agent capabilities**: Translate business KPIs into measurable technical signals before choosing exact numerical targets *(e.g., return classification precision/recall, refund calculation MAE, human handoff precision/recall, helpfulness rubric)*.
3. **Design and build**: Select base models, draft prompts, iterate subagent flows, choose autonomy (**automated vs human-in-the-loop** gating), add guardrails, and run fast informal vibe checks.
4. **Evaluate**: Build golden datasets, simulated chats, and human-validated rubrics/autoraters; enforce explicit **pre-launch gates** *(including 100% pass rate on guardrails, edge cases, and past regressions)*; capture **baseline** metrics.
5. **Optimize and hill climb**: Adjust prompts, routing, models, or architectures; measure relative deltas over baseline without introducing regressions; validate CSAT via cohort A/B tests.
6. **Deploy and monitor**: Track real-world agent override/correction rates, run sampled autoraters + weekly human calibration, and feed difficult failure logs straight back into the offline golden dataset.
