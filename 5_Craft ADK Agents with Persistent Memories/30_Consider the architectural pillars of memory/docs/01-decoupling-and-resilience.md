# Pillar 1 & 2: Decoupling, Resilience & Concurrency Control

## 1. Decoupling Memory Processing
- Isolate expensive memory extraction/consolidation behind **non-blocking API calls** to a dedicated service so latency or downstream outages never block user replies.
- Choose generation cadence by workload:
  - **Online (real-time)**: Keeps active conversation memories immediately fresh.
  - **Offline (batch)**: Backfills or mines historical logs asynchronously at lower cost.

## 2. Resilience & Scalability Under Load
- **Traffic buffering**: Place a message queue between callers and workers to absorb high-frequency event bursts without overwhelming memory generation.
- **Race condition mitigation**: Guard concurrent updates to the same memory using **optimistic locking** (version/CAS checks) or transactional commits rather than deadlocking or dropping updates.
- **Failure recovery**: Retry transient LLM/network faults using **exponential backoff**, and move exhausted permanent failures to a **Dead-Letter Queue (DLQ)** for analysis.
