# SDK Memory Retrieval Methods & Filter Composition

## 1. Four Read APIs on `client.agent_engines.memories`
- **`get(name="MEMORY_NAME")`**: Fetch one memory's full content by resource name.
- **`list(name=agent_engine.api_resource.name)`**: Iterate all stored memories cleanly via a pager.
- **`retrieve_profiles(name=..., scope={"user_id": "123"})`**: Look up consolidated structured profiles for a scope.
- **`retrieve(...)`** *(preferred for collections)*: Scoped retrieval returning `RetrieveMemoriesResponseRetrievedMemory(memory=Memory(...), distance=float)`:
  - **Similarity parameters**: `similarity_search_params={"search_query": "...", "top_k": 3}` (`top_k` defaults to `3`).
  - **Filter composition (`filter_groups`)**: Top-level list entries combine with **OR**; nested `"filters"` entries inside a group combine with **AND** (`{"key": ..., "value": {"string_value" | "double_value": ...}}`).
  - **Scope rule**: Only memories sharing the same `scope` (e.g., `{"user_id": "123"}`) consolidate and retrieve together.
