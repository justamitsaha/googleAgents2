"""Unit tests mapped 1-to-1 to specs/memory-retrieval.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_retrieval import (  # noqa: E402
    LlmRequest,
    MemoryRetrievalClient,
    PreloadMemoryTool,
    TimingAgent,
    before_model_retrieve_callback,
)
from memory_retrieval_demo import _rerank_by_importance, _rewrite_desk_query, run_demo  # noqa: E402


class MemoryRetrievalTests(unittest.TestCase):
    """Offline verification of SDK fetch methods, filters, 3D scoring, caching, and timing."""

    def test_scenario_get_list_profiles_and_or_of_ands_filter_groups(self) -> None:
        client = MemoryRetrievalClient()
        scope = {"user_id": "123"}
        m1 = client.memories.add_memory(
            fact="Prefers window seat",
            scope=scope,
            metadata={"my_string_key": {"string_value": "my_value"}, "my_double_key": {"double_value": 1.23}},
        )
        m2 = client.memories.add_memory(
            fact="Prefers dark mode",
            scope=scope,
            metadata={"my_string_key": {"string_value": "my_value"}, "my_double_key": {"double_value": 9.99}},
        )
        m3 = client.memories.add_memory(
            fact="Allergic to peanuts",
            scope=scope,
            metadata={"tier": {"string_value": "critical"}},
        )
        client.memories.set_profile(scope=scope, schema_id="user-profile", profile={"job_status": "student"})

        self.assertEqual(client.memories.get(name=m1.name).fact, "Prefers window seat")
        self.assertEqual(sum(len(p) for p in client.memories.list(page_size=2)), 3)
        self.assertEqual(
            client.memories.retrieve_profiles(name=client.engine_name, scope=scope).profiles["user-profile"]["job_status"],
            "student",
        )

        # (my_string_key=="my_value" AND my_double_key==1.23) OR (tier=="critical") -> matches m1 + m3, excludes m2
        filtered = client.memories.retrieve(
            name=client.engine_name,
            scope=scope,
            config={
                "filter_groups": [
                    {
                        "filters": [
                            {"key": "my_string_key", "value": {"string_value": "my_value"}},
                            {"key": "my_double_key", "value": {"double_value": 1.23}},
                        ]
                    },
                    {"filters": [{"key": "tier", "value": {"string_value": "critical"}}]},
                ]
            },
        )
        self.assertEqual({r.memory.name for r in filtered}, {m1.name, m3.name})
        self.assertNotIn(m2.name, {r.memory.name for r in filtered})

    def test_scenario_3d_scoring_beats_pure_vector_similarity(self) -> None:
        client = MemoryRetrievalClient()
        scope = {"user_id": "123"}
        old_trivial = client.memories.add_memory(
            fact="flight ticket flight notes",
            scope=scope,
            created_at=10.0,
            importance=0.1,
        )
        fresh_critical = client.memories.add_memory(
            fact="Peanut allergy warning for flight catering",
            scope=scope,
            created_at=1990.0,
            importance=1.0,
        )

        vec_only = client.memories.retrieve(
            name=client.engine_name,
            scope=scope,
            similarity_search_params={"search_query": "flight ticket", "top_k": 2},
            weights=(1.0, 0.0, 0.0),
            now=2000.0,
        )
        self.assertEqual(vec_only[0].memory.name, old_trivial.name)

        balanced = client.memories.retrieve(
            name=client.engine_name,
            scope=scope,
            similarity_search_params={"search_query": "flight ticket", "top_k": 2},
            weights=(0.2, 0.4, 0.4),
            now=2000.0,
        )
        self.assertEqual(balanced[0].memory.name, fresh_critical.name)

    def test_scenario_query_rewriting_reranking_and_caching(self) -> None:
        client = MemoryRetrievalClient()
        scope = {"user_id": "123"}
        client.memories.add_memory(
            fact="Prefers 4K external monitor and dark mode",
            scope=scope,
            importance=0.95,
        )

        # Without query rewriter "desk setup" finds nothing; with rewriter + cache it hits cleanly
        first = client.memories.retrieve(
            name=client.engine_name,
            scope=scope,
            similarity_search_params={"search_query": "desk setup", "top_k": 2},
            query_rewriter=_rewrite_desk_query,
            reranker=_rerank_by_importance,
            use_cache=True,
        )
        second = client.memories.retrieve(
            name=client.engine_name,
            scope=scope,
            similarity_search_params={"search_query": "desk setup", "top_k": 2},
            query_rewriter=_rewrite_desk_query,
            reranker=_rerank_by_importance,
            use_cache=True,
        )
        self.assertEqual(len(first), 1)
        self.assertEqual(first, second)
        self.assertEqual(client.memories.stats.query_rewrite_llm_calls, 1)
        self.assertEqual(client.memories.stats.rerank_llm_calls, 1)
        self.assertEqual(client.memories.stats.cache_hits, 1)

    def test_scenario_proactive_callback_and_preload_memory_tool(self) -> None:
        client = MemoryRetrievalClient()
        scope = {"user_id": "123", "app_name": "app"}
        client.memories.add_memory(fact="Prefers dark mode UI", scope=scope)

        req = LlmRequest(user_prompt="Tell me a joke")
        before_model_retrieve_callback(client.memories, scope, req)
        self.assertIn("Here is information that you have about the user:", req.config.system_instruction)
        self.assertIn("* Prefers dark mode UI", req.config.system_instruction)

        preload = PreloadMemoryTool().run(client.memories, scope=scope, query="dark mode")
        self.assertEqual(preload, ["Prefers dark mode UI"])

    def test_scenario_reactive_tool_skips_chitchat_and_fetches_on_demand(self) -> None:
        client = MemoryRetrievalClient()
        scope = {"user_id": "123"}
        client.memories.add_memory(fact="Vegetarian dinner preference", scope=scope)
        agent = TimingAgent(mode="reactive_tool", memories_api=client.memories, scope=scope)

        chitchat = agent.handle_turn("What is 2 + 2?")
        self.assertEqual(chitchat.memories_loaded, 0)
        self.assertIsNone(chitchat.tool_invoked)
        self.assertEqual(chitchat.llm_calls, 1)

        food_turn = agent.handle_turn("What food should I order for dinner?")
        self.assertEqual(food_turn.tool_invoked, "load_memory")
        self.assertEqual(food_turn.memories_loaded, 1)
        self.assertEqual(food_turn.llm_calls, 2)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["or_of_ands_matched"], 2)
        self.assertIn("old chat", summary["vector_only_top1"])
        self.assertIn("peanut allergy", summary["balanced_3d_top1"].lower())
        self.assertEqual(summary["cache_hits"], 1)
        self.assertGreater(summary["proactive_math_memories_loaded"], 0)
        self.assertEqual(summary["reactive_math_memories_loaded"], 0)


if __name__ == "__main__":
    unittest.main()
