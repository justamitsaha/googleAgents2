# Optimizing Cost of Agentic Solutions

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Cost optimization strategies`)
> **Lesson:** 14 — Optimizing cost of agentic solutions

## Purpose of This Document

Optimizing only the foundation model call misses half of what drives an agentic cloud bill. Repetitive FAQ queries trigger full model inferences unnecessarily; oversized RAG retrieval stuffs noisy chunks into prompts; always-on vector serving nodes tick 24/7 even at midnight; and unbounded reasoning loops (**fan-out**) multiply token, tool, and runtime costs within seconds. This guide targets **system-wide agentic cost levers**—**semantic caching**, **RAG pipeline pruning and reranking**, **Vector Search autoscaling**, and **four-layer fan-out control**—showing how each applies cleanly to **Cymbal Support**.

---

## What This Document Covers

1. **Semantic Caching for Agent Responses:** Bypassing model calls completely for high-frequency FAQs while accounting for query-time embedding + lookup overhead.
2. **Optimizing RAG Pipelines (`Chunk size & Top-K`, `Metadata filtering`, `Reranking`):** Improving grounding precision with fewer tokens, plus respecting the **Ranking API `100`-document step-up threshold**.
3. **Vector Index Lifecycle & Standing Costs:** Using autoscaling (`min`/`max` replicas) while honoring the `>= 2 replicas per shard` production SLA reliability floor.
4. **Limiting Agent Fan-Out (`call_llm` & `execute_tool` Spans):** Enforcing hard step caps, task-based model routing, concise tool schemas/outputs, and deterministic intra-session tool caching.
5. **Bridging to `agents-cli` & ADK 2.0:** Implementing loop caps, session-state tool caching, and OpenTelemetry span visibility cleanly—plus offline verification steps from scratch.

---

## 1. Semantic Caching for Agent Responses

User inquiries to customer-facing agents are frequently repetitive. Unlike **context caching**—which lowers input prefix rates *while still executing a model API call*—**semantic caching** matches incoming queries by vector similarity against previously answered questions and returns the cached response directly, **bypassing the model call entirely** and saving 100% of that inference request's token spend.

```mermaid
flowchart TD
    Q["Incoming User Query"] --> Emb["Embed Query + Vector Search Lookup\n(Incurs embedding + lookup cost on hits & misses)"]
    Emb --> Match{"Semantic Match Above Threshold?\n(Static / Non-Account-Specific FAQ)"}
    Match -- "Hit" --> Ret["Return Cached Answer Immediately\n($0 Model Inference Cost!)"]
    Match -- "Miss / Personalized" --> RAG["Pre-Filtered RAG + Rerank (<= 100 docs)\nTop-K Best Chunks"]
    RAG --> Loop["Loop-Capped Agent Workflow\n(Step Limit + Flash-Lite Routing + Tool Cache)"]
    Loop --> Out["Final Grounded Answer"]
```

### Design Rules & Hidden Overhead
- **How to build it on Google Cloud:** No turnkey one-click semantic cache product exists; compose one using **embeddings + Vector Search**.
- **Account for lookup costs on misses:** Every incoming request still pays for **embedding generation** (`per 1,000 characters` or `per token`) and vector similarity search—even when the cache misses.
- **When to use it:** Ideal for **stable, high-frequency FAQs**; avoid it for **account-specific queries** (e.g., *"Where is my specific order?"*) or rapidly shifting long-tail requests where hit rates stay low or stale replies risk wrong user data.

---

## 2. Optimizing RAG Pipelines

In a RAG-enabled agent, retrieved passages routinely make up the bulk of prompt input tokens—and dumping 20 policy chunks into context often degrades grounding quality compared to passing the **3 best chunks** after reranking. Shrink retrieved context without losing answer recall using three levers:

| RAG Lever | How It Cuts Context Cost | Key Constraint / Trade-Off |
| :--- | :--- | :--- |
| **Chunk size & Top-K** | Sets snippet granularity and maximum passages injected into the prompt. | Lowering `Top-K` too aggressively drops **recall**—always tune `Top-K` against your evaluation dataset while watching answer quality. |
| **Metadata filtering** | Pre-filters by product line, region, policy category, or date *before* vector similarity search. | Shrinks candidate pool cheaply and boosts relevance prior to any expensive LLM or rerank call. |
| **Reranking (`Ranking API`)** | Over-retrieves candidates cheaply, scores relevance, and passes only top passages into the LLM prompt. | **Billed per query up to `100` documents, stepping up for each extra `100`.** Keep candidate lists `<= 100` where possible, and confirm saved LLM input tokens exceed rerank spend + added latency. |

---

## 3. Index and Vector-Database Lifecycle

Because **Vector Search** uses always-on resource-based metering, serving nodes accrue **24/7 standing compute charges** regardless of query volume—no prompt edit or token reduction lowers that baseline floor.

- **Primary optimization (`Autoscaling`):** Configure **`min` and `max` replica counts** so compute instances scale down automatically during off-peak hours and scale up for daytime spikes.
- **Remember the SLA floor:** Production availability SLAs typically mandate **at least `2` replicas per shard**, setting a reliability floor above zero even during completely idle periods.

---

## 4. Limiting Agent Fan-Out

The largest cost explosion risk in production agents is **fan-out**: a single user request spawning an uncontrolled cascade of `call_llm` and `execute_tool` spans. Without hard boundaries, a confused or looping agent multiplies per-query costs rapidly. Protect unit economics with four layered controls:

1. **Iterations, turns, or steps caps:** Enforce a strict hard ceiling on steps per turn so a stuck agent fails fast rather than spinning indefinitely.
2. **Task-based model routing:** Route intermediate utility steps (tool selection, classification) to **`Flash-Lite`**, reserving **`Pro`** strictly for complex reasoning or final troubleshooting synthesis.
3. **Tool optimization (`D.U.M.B.`):** Trim unnecessary tool definitions (sent on every loop turn) and summarize verbose returned tool payloads so context stays compact across multi-step trajectories.
4. **Cache deterministic tool & retrieval results intra-session:** Store outputs of deterministic, non-volatile lookups inside session state so subsequent steps reuse the observation rather than calling the tool—and re-injecting its output tokens—again. *(For **Cymbal Support**, caching an `order-status` result for the duration of one conversation eliminates duplicate lookups on follow-up turns.)*

Combined with **Agent Runtime**'s second-granular, idle-free billing (completing and releasing quickly lowers compute charges), these controls transform unpredictable multi-step conversations into bounded, forecastable cost units.

---

## 5. Bridging System Optimization to `agents-cli` & ADK 2.0

Every system-level optimization above maps directly onto **ADK 2.0** and **`agents-cli`**:
- **Hard step caps & session tool caches in ADK `Workflow` (`google-agents-cli-adk-code`):** Track loop iterations deterministically in `FunctionNode` via `ctx.state`, enforce `RetryConfig` / `timeout` limits, and store deterministic lookup outputs in persisted `Event(output=..., state={...})` state so repeated intra-session lookups short-circuit without redundant tool/LLM turns.
- **Span-level fan-out diagnosis (`google-agents-cli-observability`):** Inspect Cloud Trace span trees (`call_llm` and `execute_tool` spans plus per-turn token totals) to catch fan-out spikes immediately in dev or production.
- **Recall-safe RAG & tool pruning (`google-agents-cli-eval`):** Tune `Top-K`, reranker cutoffs, and `Tool count` / `Tool output size` (`hillclimb.md`) against `train` and `holdout` splits so cost cuts never erode grounding recall.

---

## 6. Applying These Principles From Scratch in Any New Project

Bake system-level cost guardrails into any new agent codebase before scaling traffic:

1. **Separate Cacheable FAQs From Personalized Queries in Specs (SDD & Gherkin):**
   - Document explicit `Given / When / Then` cache eligibility rules (*static policy FAQ -> semantic cache; account/order-specific query -> bypass semantic cache*) so user-private responses never serve stale cached answers.
2. **Hard-Code Loop Caps & Deterministic Intra-Session Tool Caches:**
   - Never rely solely on prompt wording to cap loop counts—enforce step counters and deterministic lookup caches in workflow state from day one.
3. **Budget Vector Infrastructure & Rerank Caps Upfront:**
   - Size Vector Search `min_replicas >= 2` per shard for HA SLAs when estimating fixed baselines, apply metadata filters first, and keep `Ranking API` candidate batches `<= 100` documents per query.
4. **Verify Fan-Out Limits, Cache Rules & Rerank Thresholds Offline With `unittest`:**
   - Write offline `unittest` suites testing loop-termination ceilings, deterministic intra-session tool cache hits/misses, semantic-cache bypass rules for personalized queries, and `<= 100`-doc rerank batch slicing with zero live LLM or cloud calls.
