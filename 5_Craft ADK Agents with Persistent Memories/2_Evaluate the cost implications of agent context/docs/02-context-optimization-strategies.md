# Three Context Optimization Strategies

## 1. Progressive Disclosure
- Load instructions and data **only when the current step needs them**, instead of cramming a monolithic prompt upfront.
- Example: Give only Step 1 rules at conversation start; unlock Step 2 rules/data only after Step 1 completes.

## 2. Compaction
- Shrink long conversation histories to stay within the context window, cutting per-turn token cost and latency.
- Trim or condense older dialogue while preserving essential facts.

## 3. Contextual Retrieval (On-Demand Lookup)
- Query memory and external stores (databases, wikis, shared drives) via **tools at query time** instead of preloading everything at conversation start.
- Fetch external knowledge only when the user's query requires it.
