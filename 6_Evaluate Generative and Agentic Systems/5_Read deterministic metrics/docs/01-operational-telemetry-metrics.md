# Operational Telemetry for Generative & Agentic Systems

Operational telemetry measures runtime execution behavior (speed, cost, reliability)—not semantic answer quality—with near-zero overhead for CI and production alerts:

## 1. GenAI & Agentic Telemetry
- **Latency**: Track **TTFT** (Time to First Token — perceived speed) and **TTLT** (Time to Last Token — full completion duration) per component and end-to-end across sequential agent steps.
- **Cost**: Track LLM spend by modality (`text`, `image`, `audio`, `video`) plus external vector-DB, database, and third-party API costs.
- **Token count**: Monitor prompt vs completion tokens to detect context bloat.
- **Tool telemetry**:
  - Tool invocations per turn (spikes expose infinite tool-call loops).
  - Success vs timeout/crash/validation-error rates.
  - Downstream DB query latency & external HTTP status codes.

## 2. Conventional APM & User-Interaction Telemetry
- **Host CPU/RAM**: Catches code-sandbox bottlenecks causing delays independent of model speed; prune costly tools appearing in slow p90 requests that yield minimal task value.
- **Interaction signals**: Session length (turns), inter-turn delay (user confusion/cognitive load), text-vs-multimodal ratio, geo/device/network profiles.
