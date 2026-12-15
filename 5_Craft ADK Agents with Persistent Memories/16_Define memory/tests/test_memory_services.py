"""Unit tests mapped 1-to-1 to specs/memory-architecture.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_comparison_demo import run_demo  # noqa: E402
from memory_services import (  # noqa: E402
    ConversationSession,
    ExternalKnowledgeBase,
    InMemoryMemoryService,
    LangGraphAdapter,
    SessionTurn,
    VertexAiMemoryBankService,
    VertexAiRagMemoryService,
    build_agent_turn_context,
)


class MemoryArchitectureTests(unittest.TestCase):
    """Offline tests covering ADK MemoryServices, Collaborative Stack, and Memory vs RAG."""

    def _sample_session(self) -> ConversationSession:
        return ConversationSession(
            app_name="travel_app",
            user_id="alice",
            session_id="s1",
            turns=[
                SessionTurn("user", "Thanks so much for assisting with my upcoming itinerary details today."),
                SessionTurn("user", "I always prefer a window seat on flights.", tool_used="seat_selector", succeeded=True),
            ],
        )

    def test_scenario_compare_inmemory_memorybank_and_rag_memory(self) -> None:
        sess = self._sample_session()
        in_mem = InMemoryMemoryService()
        bank = VertexAiMemoryBankService()
        rag = VertexAiRagMemoryService("cymbal-prod", "corpus-1")
        for svc in (in_mem, bank, rag):
            svc.add_session_to_memory(sess)

        # InMemory requires literal keyword match; "airplane" misses raw turn saying "flights" + "window seat"
        self.assertEqual(in_mem.search_memory("travel_app", "alice", "airplane"), [])
        self.assertGreater(len(in_mem.search_memory("travel_app", "alice", "window seat")), 0)

        # VertexAiMemoryBank extracts consolidated fact and matches semantically via "airplane"
        bank_hits = bank.search_memory("travel_app", "alice", "airplane")
        self.assertTrue(any("window seat" in h.content for h in bank_hits))

        # VertexAiRag indexes full conversation chunk
        rag_hits = rag.search_memory("travel_app", "alice", "window seat")
        self.assertEqual(rag_hits[0].kind, "rag_transcript")

    def test_scenario_memory_plus_rag_combines_user_and_fact_expertise(self) -> None:
        bank = VertexAiMemoryBankService()
        bank.add_session_to_memory(self._sample_session())
        kb = ExternalKnowledgeBase(
            documents=[
                "Carry-on baggage limit is 10 kg for economy flights.",
                "Airport lounges open at 5 AM.",
            ]
        )
        ctx = build_agent_turn_context(
            app_name="travel_app",
            user_id="alice",
            query="Check airplane seat and baggage limit",
            memory_service=bank,
            knowledge_base=kb,
        )
        self.assertTrue(any("window seat" in m["content"] for m in ctx["user_memories"]))
        self.assertEqual(ctx["rag_facts"], ["Carry-on baggage limit is 10 kg for economy flights."])

    def test_scenario_compaction_and_procedural_memory(self) -> None:
        bank = VertexAiMemoryBankService()
        sess = self._sample_session()
        bank.add_session_to_memory(sess)

        # Updating window -> aisle consolidates rather than duplicating
        bank.add_session_to_memory(
            ConversationSession(
                app_name="travel_app",
                user_id="alice",
                session_id="s2",
                turns=[SessionTurn("user", "Actually I prefer an aisle seat on flights.")],
            )
        )
        user_facts = [h for h in bank.search_memory("travel_app", "alice", "seat") if h.kind == "user_fact"]
        self.assertEqual(len(user_facts), 1)
        self.assertIn("aisle seat", user_facts[0].content)

        # Procedural memory captured for tool execution
        all_user_records = bank._consolidated[("travel_app", "alice")].values()
        self.assertTrue(any(r.kind == "procedural_playbook" and "seat_selector" in r.content for r in all_user_records))

        footprint = bank.raw_vs_compacted_footprint(sess)
        self.assertLessEqual(footprint["compacted_chars"], footprint["raw_chars"])

    def test_scenario_cross_framework_interoperability(self) -> None:
        bank = VertexAiMemoryBankService()
        bank.add_session_to_memory(self._sample_session())

        lg_records = LangGraphAdapter("travel_app", bank).fetch_portable_memories("alice", "airplane seat")
        self.assertTrue(any(r["kind"] == "user_fact" and "window seat" in r["content"] for r in lg_records))
        self.assertIsInstance(lg_records[0], dict)
        self.assertEqual(set(lg_records[0].keys()), {"content", "kind", "topic", "score"})

    def test_scenario_anonymized_cross_user_insights(self) -> None:
        bank = VertexAiMemoryBankService()
        for uid in ("alice", "bob", "carol"):
            bank.add_session_to_memory(
                ConversationSession(
                    app_name="retail_app",
                    user_id=uid,
                    session_id=f"s-{uid}",
                    turns=[SessionTurn("user", "What is the return policy on jackets?")],
                )
            )
        insights = bank.aggregate_anonymized_insights("retail_app")
        self.assertEqual(insights, {"return_policy": 3})
        self.assertFalse(any(uid in insights for uid in ("alice", "bob", "carol")))

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["in_memory_keyword_hits_on_semantic_query"], [])
        self.assertTrue(summary["memory_bank_semantic_hits"])
        self.assertEqual(summary["rag_memory_hits_count"], 1)
        self.assertEqual(summary["anonymized_insights"]["return_policy"], 2)


if __name__ == "__main__":
    unittest.main()
