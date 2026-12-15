# Adaptive Rubrics & Internal Agent Diagnostics

## 1. When & Why Adaptive Rubrics Complement Fixed Rubrics
- **Adaptive rubric**: Evaluation pattern where a generator LLM produces a customized rubric for each input based on prompt requirements and context.
- **Core strengths**:
  - Evaluates heterogeneous open-ended tasks *(e.g., generating a poetry rubric on turn 1 and a Python debugging rubric on turn 2)*.
  - Accelerates **malfunction analysis while hill climbing** by dynamically generating context-aware rubrics for every internal tool call to isolate failing components.

## 2. Fixed vs Adaptive Comparison
| Type | Best Use Case | Primary Advantage | Core Risk |
|---|---|---|---|
| **Fixed Rubric** | Narrow, high-stakes workflows | High auditability, consistent longitudinal tracking, autorater-friendly | Rigid; cannot scale across broad task variety |
| **Adaptive Rubric** | Open-ended tasks, creative outputs, internal tool triage | Infinite task flexibility & fast component triage | Inconsistent rubric quality; unsuited to global aggregation |
