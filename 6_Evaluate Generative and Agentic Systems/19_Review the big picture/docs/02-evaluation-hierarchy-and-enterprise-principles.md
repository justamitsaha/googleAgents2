# Evaluation Hierarchy & Enterprise Principles

## 1. Three-Tier Evaluator Hierarchy
- **Deterministic checks**: Cheapest and fastest; use first as early CI/runtime filters.
- **Human annotation**: Gold standard; use to build golden datasets, author rubrics, and calibrate judges.
- **Calibrated autoraters**: Scale human-validated rubrics economically across large datasets and monitoring.

## 2. Four Production Guardrails
- **Prevent uncalibrated scaling**: Poorly calibrated rubrics against human judgment are the most common evaluation failure point.
- **Separate audiences**: Distinguish high-level system readiness evaluations *(stakeholders)* from granular technical diagnostics *(engineering hill climbing)*.
- **Viability constraint**: High accuracy fails in production if latency breaks user tolerance or compute/API cost outweighs business value.
- **Closed loop**: Combine live production telemetry with synthetic gap-filling so eval suites continuously reflect real usage.
