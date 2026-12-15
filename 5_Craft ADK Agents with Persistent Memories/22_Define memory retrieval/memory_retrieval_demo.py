"""Offline demo of SDK retrieval APIs, OR-of-ANDs filters, 3D scoring, caching, and timing."""

from __future__ import annotations

import json

from memory_retrieval import MemoryRetrievalClient, RetrievedMemory, TimingAgent


def _rewrite_desk_query(query: str) -> str:
    if "desk setup" in query.lower():
        return "ergonomic monitor dark mode preference"
    return query


def _rerank_by_importance(_query: str, items: list[RetrievedMemory]) -> list[RetrievedMemory]:
    return sorted(items, key=lambda r: (r.memory.importance, r.combined_score), reverse=True)


def run_demo() -> dict[str, object]:
    """Demonstrate get/list/retrieve_profiles/retrieve, 3D scoring, caching, and timing."""
    client = MemoryRetrievalClient()
    scope = {"user_id": "123", "app_name": "concierge"}

    m1 = client.memories.add_memory(
        fact="Mentioned random flight delay in old chat",
        scope=scope,
        metadata={"category": {"string_value": "travel"}, "priority": {"double_value": 1.0}},
        created_at=100.0,
        importance=0.2,
    )
    client.memories.add_memory(
        fact="Strict peanut allergy dietary requirement for all flight meals",
        scope=scope,
        metadata={"category": {"string_value": "health"}, "priority": {"double_value": 2.0}},
        created_at=1950.0,
        importance=1.0,
    )
    client.memories.add_memory(
        fact="Prefers 4K external monitor and dark mode for coding desk",
        scope=scope,
        metadata={"category": {"string_value": "workspace"}, "priority": {"double_value": 1.5}},
        created_at=1900.0,
        importance=0.8,
    )
    client.memories.set_profile(
        scope=scope,
        schema_id="user-profile",
        profile={"technical_stack": "ADK, Python", "job_status": "student"},
    )

    single = client.memories.get(name=m1.name)
    pages = client.memories.list(page_size=2)
    profiles = client.memories.retrieve_profiles(name=client.engine_name, scope=scope)

    # OR-of-ANDs filter_groups: (category=="travel" AND priority==1.0) OR (category=="health")
    filtered = client.memories.retrieve(
        name=client.engine_name,
        scope=scope,
        config={
            "filter_groups": [
                {
                    "filters": [
                        {"key": "category", "value": {"string_value": "travel"}},
                        {"key": "priority", "value": {"double_value": 1.0}},
                    ]
                },
                {
                    "filters": [
                        {"key": "category", "value": {"string_value": "health"}},
                    ]
                },
            ]
        },
    )

    # Vector-only vs 3D balanced ranking on "flight" query
    vec_only = client.memories.retrieve(
        name=client.engine_name,
        scope=scope,
        similarity_search_params={"search_query": "flight", "top_k": 2},
        weights=(1.0, 0.0, 0.0),
        now=2000.0,
    )
    balanced_3d = client.memories.retrieve(
        name=client.engine_name,
        scope=scope,
        similarity_search_params={"search_query": "flight", "top_k": 2},
        weights=(0.35, 0.30, 0.35),
        now=2000.0,
    )

    # Query rewriter + reranker + cache hit
    client.memories.retrieve(
        name=client.engine_name,
        scope=scope,
        similarity_search_params={"search_query": "desk setup", "top_k": 2},
        query_rewriter=_rewrite_desk_query,
        reranker=_rerank_by_importance,
        use_cache=True,
        now=2000.0,
    )
    cached_second = client.memories.retrieve(
        name=client.engine_name,
        scope=scope,
        similarity_search_params={"search_query": "desk setup", "top_k": 2},
        query_rewriter=_rewrite_desk_query,
        reranker=_rerank_by_importance,
        use_cache=True,
        now=2000.0,
    )

    # Proactive vs Reactive timing
    proactive = TimingAgent(mode="proactive_callback", memories_api=client.memories, scope=scope)
    reactive = TimingAgent(mode="reactive_tool", memories_api=client.memories, scope=scope)
    pro_math = proactive.handle_turn("What is 2 + 2?")
    react_math = reactive.handle_turn("What is 2 + 2?")
    react_food = reactive.handle_turn("What food is safe for my dinner order?")

    return {
        "get_fact": single.fact,
        "list_page_count": len(pages),
        "profile_stack": profiles.profiles["user-profile"]["technical_stack"],
        "or_of_ands_matched": len(filtered),
        "vector_only_top1": vec_only[0].memory.fact,
        "balanced_3d_top1": balanced_3d[0].memory.fact,
        "cached_top1": cached_second[0].memory.fact,
        "cache_hits": client.memories.stats.cache_hits,
        "proactive_math_memories_loaded": pro_math.memories_loaded,
        "reactive_math_memories_loaded": react_math.memories_loaded,
        "reactive_food_llm_calls": react_food.llm_calls,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
