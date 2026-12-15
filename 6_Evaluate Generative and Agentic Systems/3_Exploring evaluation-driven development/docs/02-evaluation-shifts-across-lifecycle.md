# Shifting Evaluation Strategy Across Stages

Maturing from prototype to production requires avoiding two traps: **over-engineering evals too early** and **relying on informal vibe checks too late**.

## 1. Three Core Transitions
- **Qualitative vibes -> Quantitative metrics**: Early fast vibe checks verify basic feasibility; tuning/hill-climbing requires repeatable numeric scores so prompt fixes don't silently regress other flows.
- **Component -> System-level**: Early checks validate isolated tasks (ID extraction, 15% fee math); pre-launch checks validate orchestrated multi-agent pipelines (routing + calculation + escalation).
- **Offline simulation -> Online telemetry**: Pre-launch sandboxes run heavy LLM-as-a-judge + human annotations; production uses lightweight logged telemetry (`agent correction rates`) + sampled autoraters with periodic human calibration.

## 2. Lifecycle Evaluation Matrix
| Phase & Goal | Focus | Evaluators | Tools / Datasets |
|---|---|---|---|
| **Design** *(feasibility & agency)* | Model limits, architecture fit | Developers (manual/ad-hoc) | Vibe checks, informal queries |
| **Evaluate** *(readiness & baseline)* | Correctness, rubric quality, guardrails | Hybrid: humans + autoraters | Golden datasets, validated simulated chats & rubrics |
| **Optimize / Hill Climb** *(deltas & safety)* | Positive deltas vs baseline, quality/cost/latency | Automated scripts & autoraters | Golden datasets, regression suites, simulated data |
| **Deploy & Monitor** *(drift & new edges)* | Telemetry, support overrides, usage drift | Live users, support reps, loggers | Sampled prod logs, alerts, surveys -> feedback loop |
