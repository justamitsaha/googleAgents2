# Memory Agent Evaluation Metrics

Evaluation verifies three layers against a curated **golden set**:

## 1. Layer 1 — Generation Quality *("Did it remember the right things?")*
- **Precision**: Share of generated memories that are accurate and relevant; prevents noise pollution from an over-eager extractor.
- **Recall**: Share of golden facts actually captured; prevents missing critical user details.
- **F1-score**: Harmonic mean of precision and recall, combining both into one balanced metric: $2PR / (P + R)$.

## 2. Layer 2 — Retrieval Performance *("Can it find them in time?")*
- **Recall@K**: Fraction of queries (or relevant target memories) successfully surfaced inside the top `K` retrieved results.
- **Latency**: Hot-path execution time must stay within strict user-facing budgets (e.g., `< 200 ms`).

## 3. Layer 3 — End-to-End Task Success *("Did memory improve outcomes?")*
- Uses downstream task prompts and an LLM **judge** (or factual verifier) comparing final agent answers against golden answers to measure real-world memory impact.
