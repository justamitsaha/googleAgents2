# Defining Memory Retrieval: SDK APIs, 3D Scoring, Refinements & Timing Modes

## Purpose of This Document

Writing memories is only valuable when your agent retrieves the *right* memory at the *right* moment—without drowning the context window in outdated trivia or slowing down simple turns. This guide explains the four read APIs on `client.agent_engines.memories`, how `filter_groups` express `(AND)` inside `(OR)` metadata filters, why combining **relevance + recency + importance** beats vector-only similarity, how **query rewriting**, **reranking**, and **caching** trade cost for precision, and when to choose **Proactive** (`PreloadMemoryTool` / `before_model_callback`) vs. **Reactive** (`LoadMemoryTool`) retrieval timing.

## What This Document Covers

1. **Four SDK Retrieval APIs & Composable Metadata Filters:** Using `get`, `list`, `retrieve_profiles`, and `retrieve` with `filter_groups`.
2. **Three-Dimensional Scoring (Relevance + Recency + Importance):** Why vector distance alone fails on stale high-keyword matches.
3. **Refinement Accuracy vs. Latency & Cost:** Query rewriting, LLM reranking, specialized retrievers, and caching mitigation.
4. **Proactive vs. Reactive Retrieval Timing:** Comparing `PreloadMemoryTool` / `before_model_callback` against `LoadMemoryTool`.
5. **Architecture & End-to-End Walkthrough:** Mapping concepts onto [`memory_retrieval.py`](memory_retrieval.py), [`memory_retrieval_demo.py`](memory_retrieval_demo.py), [`specs/memory-retrieval.md`](specs/memory-retrieval.md), and [`tests/test_memory_retrieval.py`](tests/test_memory_retrieval.py).
6. **Local Verification:** Running the offline `unittest` suite and retrieval demo.
7. **Applying These Principles From Scratch:** Designing fast, accurate, cost-aware retrieval in any new project.

---

## 1. Four SDK Retrieval APIs & Composable Metadata Filters

`client.agent_engines.memories` exposes four complementary read methods:

| Method | Purpose | Notes |
| :--- | :--- | :--- |
| `get(name="MEMORY_NAME")` | Fetch a single memory's full content | Direct resource lookup by exact name. |
| `list(name=engine.api_resource.name)` | Inspect/audit all stored memories | Returns paginated batches. |
| `retrieve_profiles(name=..., scope=...)` | Read consolidated structured user profiles | Lookup by `(scope, schema_id)`. |
| `retrieve(...)` *(preferred for collections)* | Scoped similarity search + metadata filtering | Returns `RetrievedMemory` items (`memory` + `distance`); `similarity_search_params={"search_query": "...", "top_k": 3}` defaults `top_k` to `3`. |

### Filter Composition (`filter_groups`) & Scope Rule
- Only memories matching the exact same `scope` (e.g., `{"user_id": "123"}`) consolidate and retrieve together.
- Inside `config["filter_groups"]`, **top-level list elements combine with `OR`**, while **nested `"filters"` entries inside a single group combine with `AND`** over typed metadata values (`string_value`, `double_value`, `bool_value`, `timestamp_value`).

---

## 2. Three-Dimensional Scoring (Beyond Vector-Only Search)

Relying purely on embedding distance causes an old, low-value note packed with matching keywords (*"Mentioned random flight delay in old chat"*) to outrank a critical, recent preference (*"Strict peanut allergy dietary requirement for all flight meals"*).

Blending three scoring signals prevents stale trivia from crowding out safety or current intent:
1. **Relevance:** Query similarity (`1.0 - distance`) to the current prompt.
2. **Recency:** Freshness based on creation/update age.
3. **Importance:** Criticality score `[0.0, 1.0]` assigned when the memory was generated.

---

## 3. Refinement Techniques vs. Latency, Cost & Caching

When baseline retrieval misses indirect phrasing (for example, searching `"desk setup"` when the stored memory says `"Prefers 4K external monitor and dark mode"`), three refinement strategies help—each carrying real runtime cost:

- **Query rewriting:** An LLM expands vague queries before search (+1 LLM call).
- **Reranking:** Over-fetch candidate memories and use an LLM/ranker to re-order by criticality (+LLM latency/cost).
- **Specialized retrievers:** Fine-tuned domain embeddings (requires labeled training pairs and training cost).
- **Caching mitigation:** Cache results keyed by normalized `(scope, query, top_k, weights, pipeline_flags)` so repeated identical requests skip extra query-rewrite and rerank LLM calls.

---

## 4. Proactive vs. Reactive Retrieval Timing

| Timing Strategy | Mechanism | Runtime Behavior & Tradeoff |
| :--- | :--- | :--- |
| **Proactive** *(Every Turn)* | `PreloadMemoryTool()` or custom `before_model_callback` appending facts to `llm_request.config.system_instruction` | Guarantees memories are always present in `1` LLM call, though unrelated turns still pay lookup latency unless cached. |
| **Reactive** *(Memory-as-a-Tool)* | `LoadMemoryTool()` or custom `load_memory(query: str, tool_context: ToolContext)` wrapping `tool_context.search_memory(query)` | Chitchat (*"What is 2 + 2?"*) skips lookup completely (`0` memories loaded, `1` LLM call); memory-needed queries incur `2` LLM calls (tool decision + final answer). |

> **Tip for reactive custom tools:** Always describe **what categories of memory are stored** inside the tool docstring (`load_memory.description`) so the LLM reliably recognizes *when* to invoke retrieval.

---

## 5. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Turn[Incoming User Turn] --> Mode{Retrieval Timing}
    Mode -->|Proactive: PreloadMemoryTool /\nbefore_model_callback| Auto[Fetch + Inject System Instruction]
    Mode -->|Reactive: LoadMemoryTool /\ncustom load_memory| Decide{Agent Needs Memory?}
    Decide -->|No| Skip[Skip Retrieval Latency]
    Decide -->|Yes (+1 tool hop)| ToolCall[tool_context.search_memory]

    Auto & ToolCall --> Cache{Cache Hit?}
    Cache -->|Yes| Fast[Return Cached Results]
    Cache -->|No| Pipe[Query Rewrite -> Filter OR-of-ANDs\n-> Score Relevance + Recency + Importance -> Rerank]
    Pipe --> Fast
```

Inspect the lesson modules alongside this diagram:

1. **Specification ([`specs/memory-retrieval.md`](specs/memory-retrieval.md)):** Defines SDD rationale, Mermaid flow, pinned `top_k=3` / 3D weights, component contracts, and five Gherkin acceptance scenarios.
2. **Core Implementation ([`memory_retrieval.py`](memory_retrieval.py)):**
   - `_MemoriesEndpoint` / `MemoryRetrievalClient` implements `get()`, paginated `list()`, `retrieve_profiles()`, and `retrieve()` with `_matches_filter_groups()` evaluating `(AND)` inside `(OR)` filter groups.
   - `retrieve()` combines `(w_rel * relevance) + (w_rec * recency) + (w_imp * mem.importance)`, invokes optional `query_rewriter` and `reranker`, tracks `RetrievalStats`, and populates `_cache` when `use_cache=True` (invalidating automatically on `add_memory()`).
   - `PreloadMemoryTool`, `LoadMemoryTool`, `before_model_retrieve_callback()`, and `TimingAgent` model Proactive (`llm_calls=1`) vs. Reactive (`llm_calls=1` on chitchat, `2` on memory lookup) execution traces.
3. **Runnable Demo ([`memory_retrieval_demo.py`](memory_retrieval_demo.py)):** Demonstrates `get`, `list`, `retrieve_profiles`, `(category=="travel" AND priority==1.0) OR (category=="health")` filtering, vector-only vs. balanced 3D ranking on `"flight"`, `"desk setup"` rewriting/reranking with a cache hit (`cache_hits: 1`), and Proactive vs. Reactive handling of `"What is 2 + 2?"` vs. `"What food is safe for my dinner order?"`.
4. **Automated Tests ([`tests/test_memory_retrieval.py`](tests/test_memory_retrieval.py)):** `MemoryRetrievalTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python memory_retrieval_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryRetrievalTests` pass (`OK`).
- `memory_retrieval_demo.py` prints JSON confirming:
  - `or_of_ands_matched: 2`
  - `vector_only_top1: "Mentioned random flight delay in old chat"` vs. `balanced_3d_top1: "Strict peanut allergy dietary requirement for all flight meals"`
  - `cache_hits: 1`
  - `proactive_math_memories_loaded: 3` vs. `reactive_math_memories_loaded: 0` and `reactive_food_llm_calls: 2`.

---

## 7. Applying These Principles From Scratch in Any New Project

To engineer fast, high-precision retrieval in any brand-new agent system:

1. **Use Scoped Structured Retrieval + OR-of-ANDs Filters:** Isolate every query by `(user_id, app_name)` and push coarse topic/category constraints into deterministic metadata `filter_groups` before ranking.
2. **Never Rank by Vector Similarity Alone:** Record `created_at` and an `importance` weight on generation so safety constraints and recent corrections beat stale keyword matches.
3. **Cache Before Adding LLM Refinements:** If you introduce query rewriting or reranking for vague prompts, cache repeat lookups and invalidate on writes so cost stays bounded.
4. **Pick Proactive vs. Reactive Deliberately:** Use `PreloadMemoryTool` / `before_model_callback` when nearly every turn relies on user context; switch to `LoadMemoryTool` (with a specific tool docstring describing stored memories) when most turns are general Q&A or chitchat.
5. **Verify Ranking & Timing Offline:** Write Gherkin + `unittest` scenarios proving stale noise loses to critical recent facts and that chitchat triggers zero unnecessary memory lookups.
