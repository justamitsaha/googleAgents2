# Agent Data Locations: Dashboard vs. Traces

Evaluators read recorded conversations and invocations—check two tabs under your deployment before and during debugging:

- **`Dashboard` tab (summary counts)**:
  - Displays high-level **session** and **agent invocation** counts plus quality trend charts (on its `Evaluation` view once monitors run).
  - First readiness signal: **zero counts = nothing to evaluate yet**.
- **`Traces` tab (raw conversation data)**:
  - Stores actual **traces** (single invocations) and **sessions** (multi-turn conversations) graded by evaluators.
  - Open any single conversation here for turn-by-turn inspection.
