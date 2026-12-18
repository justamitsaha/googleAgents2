# Spec: Memory Retrieval, 3D Ranking, Refinements, and Timing Modes

## 1. Background ("Why")

Storing high-quality memories is wasted effort if retrieval pulls stale small talk, ignores critical allergies, misses vague user phrasings, or hits embedding/LLM pipelines on turns like `"What is 2 + 2?"`. Effective retrieval balances precision, latency, and token budget through four deterministic mechanisms:
- **Structured query surface & OR-of-ANDs metadata filters:** Separating `get`, `list`, `retrieve_profiles`, and scoped `retrieve` with composable `filter_groups` lets callers pinpoint collection records cleanly without cross-scope leaks.
- **3D scoring (`relevance`, `recency`, `importance`):** Blending embedding similarity with freshness and criticality ensures critical safety facts outrank older trivial keyword matches.
- **Refinement + caching tradeoff:** Query rewriting and reranking rescue vague queries like `"desk setup"`, while cache hits prevent repeated LLM rewrites and reranks on identical lookups.
- **Proactive vs. Reactive timing:** Injecting upfront via `PreloadMemoryTool` / `before_model_callback` guarantees availability, while `LoadMemoryTool` avoids retrieval latency completely on chitchat.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `re`, `uuid`, `json`, `unittest`)
- **SDK Reference Surface:** `client.agent_engines.memories.{get, list, retrieve_profiles, retrieve}`, `PreloadMemoryTool`, `LoadMemoryTool`, `before_model_callback`
- **Default Retrieval Parameters:** `top_k=3`, 3D `weights=(0.5, 0.25, 0.25)` `(relevance, recency, importance)`

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `_MemoriesEndpoint` / `MemoryRetrievalClient` | Four-method retrieval client | `get(name)` (raises `KeyError` if missing), `list(page_size)`, `retrieve_profiles(name, scope)`, `retrieve(...)` |
| `_matches_filter_groups()` | Composable metadata filter | Outer `filter_groups` OR-ed; inner `"filters"` list AND-ed over typed values (`string_value`, `double_value`, `bool_value`, `timestamp_value`) |
| 3D Scoring & Refinement Pipeline | Candidate ranker & cache | Computes `(w_rel * rel) + (w_rec * rec) + (w_imp * imp)`, runs optional `query_rewriter` & `reranker`, caches results when `use_cache=True` and `filter_groups` empty |
| `PreloadMemoryTool` & `before_model_retrieve_callback` | Proactive retrieval paths | Always load memories on every turn (`llm_calls=1`, appends `* <fact>` to `system_instruction`) |
| `LoadMemoryTool` & `TimingAgent` | Reactive tool-based retrieval | Skips retrieval on chitchat (`llm_calls=1`, `memories_loaded=0`); invokes `load_memory` on memory-dependent prompts (`llm_calls=2`) |

**Retrieval Invariants:**
1. Queries without matching `scope` return empty results; `(A AND B) OR (C)` evaluates each group atomically before combining across groups.
2. Adding a new memory invalidates `_cache` automatically.
3. Cache hits return cached `RetrievedMemory` results without incrementing `query_rewrite_llm_calls` or `rerank_llm_calls`.

## 5. Gherkin Scenarios

```gherkin
Feature: Memory Retrieval Methods, 3D Scoring, Refinements, and Timing

  Scenario: Executing get, list, retrieve_profiles, and OR-of-ANDs filter_groups
    Given Memory Retrieval storage with user "123" structured profile and 3 tagged collection memories
    When get, list, retrieve_profiles, and retrieve with 2 OR filter_groups (each having AND filters) are called
    Then get fetches the exact memory, list paginates all memories, retrieve_profiles returns the profile dict
    And retrieve evaluates (A AND B) OR (C) cleanly across filter_groups

  Scenario: 3D scoring (Relevance + Recency + Importance) outperforms pure vector similarity
    Given an older, trivial flight-mention memory with high keyword match and a recent high-importance allergy memory
    When retrieving with vector-only weights vs balanced 3D weights (relevance + recency + importance)
    Then pure vector similarity ranks the trivial old match first while balanced 3D weights elevate the recent critical memory

  Scenario: Applying query rewriting, LLM reranking, and caching mitigation
    Given a vague query "desk setup" and enabled query_rewriter + reranker + RetrievalCache
    When retrieval runs the first time vs a repeated identical request
    Then first execution invokes query rewriter + reranker and populates cache
    And the second identical request returns cached results with zero extra LLM calls

  Scenario: Comparing Proactive PreloadMemoryTool and before_model_callback injection
    Given user "123" has stored memories in scope {"user_id": "123", "app_name": "app"}
    When Proactive agent handles a turn via before_model_callback
    Then llm_request.config.system_instruction is augmented with user facts automatically even when unrelated

  Scenario: Comparing Reactive LoadMemoryTool / custom load_memory on memory vs chitchat turns
    Given a Reactive agent whose custom load_memory docstring advertises stored dietary preferences
    When answering chitchat "What is 2 + 2?"
    Then memory retrieval count equals 0
    When answering "What food should I order for dinner?"
    Then the agent invokes load_memory and incorporates retrieved dietary preference
```
