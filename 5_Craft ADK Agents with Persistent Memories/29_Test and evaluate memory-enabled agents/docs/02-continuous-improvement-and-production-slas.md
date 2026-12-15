# Continuous Improvement & Production SLAs

## 1. Build–Evaluate–Deploy–Monitor Feedback Loop
- Evaluation drives iterative tuning: establish a **baseline** -> analyze generation/retrieval failures -> refine prompts, topic rules, or ranking -> **re-evaluate** to quantify gains.

## 2. Production Readiness Requirements
- **Hot-path retrieval SLA**: Memory search executes inline before answering; enforce sub-second limits (typically `< 200 ms`).
- **Async generation/consolidation throughput**: Although extraction/consolidation run in the background, pipeline capacity must sustain peak event volume without unbounded backlog growth.
