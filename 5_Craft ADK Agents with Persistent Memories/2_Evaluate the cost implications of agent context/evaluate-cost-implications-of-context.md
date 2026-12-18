# Evaluate the Cost Implications of Agent Context

## Purpose of This Document

On Turn 1 of a prototype, resending the full system prompt, an entire wiki, and every previous message feels harmless. By Turn 12 of a real customer session, that naive pattern explodes input token counts quadratically, slows response latency, degrades reasoning accuracy, and can overflow the model's context window.

**The purpose of this document** is to explain the **economic, latency, and quality tradeoffs** of unbounded agent context, teach the **three context optimization strategies** (**Progressive Disclosure**, **Compaction**, and **Contextual Retrieval**), and walk through how this folder quantifies their savings offline against a naive baseline.

### What This Document Covers
1. **Why Unbounded Conversation Logs Fail**: Context overflow, quadratic $O(N^2)$ token cost, latency growth, and reasoning noise.
2. **Three Context Optimization Strategies**: How Progressive Disclosure, Compaction, and Contextual Retrieval work together.
3. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`context_cost_optimizer.py`](context_cost_optimizer.py), [`cost_benchmark_demo.py`](cost_benchmark_demo.py), and [`tests/test_context_cost.py`](tests/test_context_cost.py).
4. **Local Verification**: Running the offline test suite and 12-turn benchmark demo.
5. **Applying These Principles From Scratch in Any New Project**: A practical checklist for keeping multi-turn agents fast, affordable, and within context limits.

---

## 1. Context Cost, Latency & Quality Tradeoffs

### Why Unbounded Conversation Logs Fail
Treating conversation history as an immutable log and resending all of it on every turn causes four compounding problems:
1. **Context window overflow:** Exceeding the model's maximum token limit causes API calls to fail outright.
2. **Compounding API cost:** Providers bill per input and output token; resending an ever-growing transcript drives **quadratic** ($O(N^2)$) cumulative input token cost across a session.
3. **Higher latency:** Larger input payloads take longer to prefill and process, slowing down every subsequent turn.
4. **Degraded reasoning quality:** Irrelevant older tokens dilute attention and increase autoregressive errors.

### Finding the Balance
- **Too much context** → slow, expensive, and noisy.
- **Too little context** → loses critical facts, causing wrong or off-topic answers.
- **The goal:** Carry **only what is needed** for the active turn.

---

## 2. Three Context Optimization Strategies

```mermaid
flowchart LR
    subgraph NAIVE["Naive (Unbounded Log + Preloaded Prompt)"]
        N1["Monolithic Prompt + Entire Wiki + Full History"] --> N2["O(N^2) Tokens -> High Cost, Slow Latency, Window Overflow"]
    end
    subgraph OPT["Optimized Context Pipeline"]
        PD["1. Progressive Disclosure (Active step rules only)"] --> COMP["2. Compaction (Bounded history + pinned facts)"]
        CR["3. Contextual Retrieval (Query-time tool lookup)"] --> COMP
        COMP --> OUT["Bounded Tokens -> Low Cost, Fast Latency, High Signal"]
    end
```

1. **Progressive Disclosure:**
   Load instructions and data **only when the active step needs them** instead of stuffing every step's rules into one monolithic prompt upfront. For example, give only Step 1 (*Verify Identity*) rules at conversation start, and unlock Step 2 (*Process Refund*) rules only after Step 1 completes.
2. **Compaction:**
   Shrink long conversation histories to stay under a strict token cap (`history_cap_tokens`), condensing older dialogue while **preserving pinned critical facts** (such as `order_id=ORD-900`) and the newest turns.
3. **Contextual Retrieval (On-Demand Lookup):**
   Query memory and external stores (databases, wikis, shared drives) via **tools at query time** instead of preloading entire knowledge bases at conversation start—fetching only the matching articles when a query requires them.

---

## 3. End-to-End Walkthrough of the Reference Implementation

This lesson folder quantifies the difference between the naive baseline and the 3-strategy optimized pipeline in pure Python:

1. **Cost & Optimization Engine ([`context_cost_optimizer.py`](context_cost_optimizer.py)):**
   - `PricingModel` estimates per-turn dollar cost (`$0.30 / 1M` input, `$1.20 / 1M` output) and latency (`180 ms` base + `35 ms / 1k` input tokens).
   - `CompactionStrategy` keeps `pinned_facts` intact, retains recent turns within `history_cap_tokens`, summarizes older turn counts, and trims oversized turn bodies if needed.
   - `ProgressiveDisclosureEngine` exposes only the current `WorkflowStep.instructions` until `advance()` unlocks the next step.
   - `ContextualRetriever` contrasts `preload_all_text()` against query-time `lookup(query, top_k=1)`.
   - `simulate_naive_vs_optimized()` runs both pipelines over the same multi-turn query list and computes `overflow_turn` and `token_reduction_pct`.
2. **12-Turn Benchmark Demo ([`cost_benchmark_demo.py`](cost_benchmark_demo.py)):**
   - Simulates 12 verbose turns against a `900`-token window and a 10-article knowledge base (`topic_1..9` + `customs_duty_fees`).
   - Observed demo output: the **naive** pipeline consumes **`18,212` input tokens** (`$0.00604`, `233.12 ms` avg latency) and overflows on **Turn 1**, while the **optimized** pipeline uses **`2,750` input tokens** (`$0.001401`, `188.02 ms` avg latency) with **zero overflow**—an **`84.9%` token reduction**.
3. **1-to-1 Gherkin Verification ([`tests/test_context_cost.py`](tests/test_context_cost.py) & [`specs/context-cost-optimization.md`](specs/context-cost-optimization.md)):**
   - Tests naive overflow vs. optimized savings, `CompactionStrategy` token capping + pinned fact preservation, `ProgressiveDisclosureEngine` step gating, and `ContextualRetriever` selective lookup.

---

## 4. Local Verification

From this lesson directory, run the offline unit tests and 12-turn cost benchmark:
- **Run all 4 tests:** `python -m unittest discover -s tests -v`
- **Run the naive vs. optimized benchmark:** `python cost_benchmark_demo.py`

---

## 5. Applying These Principles From Scratch in Any New Project

When building a multi-turn or knowledge-heavy agent from scratch, control context cost early:

1. **Cap conversation history and pin critical facts:** Set a strict `history_cap_tokens` budget and pass non-negotiable IDs (`order_id`, `user_id`, active status) as `pinned_facts` so compaction never erases them.
2. **Split multi-stage prompts with Progressive Disclosure:** Break long multi-step procedures into step-scoped instructions unlocked only as each stage completes.
3. **Replace preloaded docs with query-time retrieval tools:** Keep wikis and policy catalogs behind search/lookup tools so only relevant passages enter the context window.
4. **Benchmark multi-turn scaling—not just Turn 1:** Test your agent across 10–15 simulated turns to catch quadratic token growth and window overflows before shipping.
