"""Unit tests mapped to specs/context-engineering.md."""

from __future__ import annotations

import unittest

from context_engine import (
    ContextManager,
    MemoryBank,
    SessionStore,
    SkillsRegistry,
    estimate_tokens,
)
from context_lifecycle_demo import demo_llm, run_context_demo


class ContextEngineeringTests(unittest.TestCase):
    """Validates 3-category payload anatomy, anti-rot compression, pruning, and ADK triad."""

    def setUp(self) -> None:
        self.sessions = SessionStore()
        self.memory = MemoryBank()
        self.skills = SkillsRegistry()
        self.skills.register("billing-playbook", ("billing", "dispute"), "Check ledger first.")
        self.skills.register("travel-policy", ("flight", "hotel"), "Economy class only.")

        self.mgr = ContextManager(
            system_instruction="Be accurate and concise.",
            tool_schemas=({"name": "lookup_invoice"},),
            few_shot_examples=("Q: Balance? A: Use lookup_invoice.",),
            sessions=self.sessions,
            memory_bank=self.memory,
            skills_registry=self.skills,
            rag_docs=[
                "Billing dispute SLA is 3 business days.",
                "Travel expense cap is $200/night.",
            ],
            history_budget_tokens=70,
        )

    def test_scenario_payload_assembles_all_three_categories(self) -> None:
        self.memory.consolidate("u1", ["User prefers billing summaries in CSV."])
        self.sessions.append_turn("s1", "user", "Hi")
        self.sessions.set_scratchpad_value("s1", "active_step", "lookup")

        out = self.mgr.run_turn(
            user_id="u1",
            session_id="s1",
            user_prompt="Check billing dispute status",
            llm_fn=demo_llm,
        )
        p = out["payload"]
        self.assertEqual(p.behavior.system_instruction, "Be accurate and concise.")
        self.assertEqual(len(p.behavior.tool_schemas), 1)
        self.assertEqual(len(p.evidence.long_term_memories), 1)
        self.assertEqual(len(p.evidence.rag_documents), 1)
        self.assertEqual(len(p.evidence.loaded_skills), 1)
        self.assertEqual(p.immediate.scratchpad["active_step"], "lookup")

    def test_scenario_history_compression_prevents_context_rot(self) -> None:
        for i in range(8):
            self.sessions.append_turn("s1", "user", f"Message {i}: verbose context padding " * 3)

        retrieved = self.mgr.retrieve("u1", "s1", "Final billing question")
        payload = self.mgr.assemble(retrieved, "Final billing question")

        self.assertTrue(payload.was_compressed)
        self.assertTrue(payload.immediate.history_summary.startswith("Earlier summary:"))
        history_tokens = estimate_tokens(payload.immediate.history_summary) + sum(
            estimate_tokens(t["text"]) for t in payload.immediate.recent_turns
        )
        self.assertLessEqual(history_tokens, self.mgr.history_budget_tokens)

    def test_scenario_irrelevant_memories_and_skills_are_pruned(self) -> None:
        self.memory.consolidate(
            "u1",
            [
                "User prefers CSV tables for billing dispute reports.",
                "User likes window seats on flights.",
            ],
        )
        retrieved = self.mgr.retrieve("u1", "s1", "Resolve quarterly billing dispute")
        payload = self.mgr.assemble(retrieved, "Resolve quarterly billing dispute")

        self.assertEqual(len(payload.evidence.long_term_memories), 1)
        self.assertIn("billing", payload.evidence.long_term_memories[0].lower())
        self.assertEqual(len(payload.evidence.loaded_skills), 1)
        self.assertIn("billing-playbook", payload.evidence.loaded_skills[0])

    def test_scenario_hot_path_before_llm_and_background_persist_after(self) -> None:
        seen_order: list[str] = []

        def spy_llm(payload):
            seen_order.append(f"llm_saw_user_prompt:{payload.immediate.user_prompt}")
            return {"answer": "Noted.", "extracted_memories": ["User prefers concise CSV tables."]}

        out = self.mgr.run_turn(
            user_id="u1",
            session_id="s1",
            user_prompt="Please use concise CSV tables.",
            llm_fn=spy_llm,
        )
        self.assertEqual(len(seen_order), 1)
        self.assertEqual(out["consolidated_memories"], ["User prefers concise CSV tables."])
        self.assertEqual(len(self.mgr.background_jobs), 1)

    def test_scenario_session_scratchpad_vs_cross_session_memory_bank(self) -> None:
        self.mgr.run_turn(
            user_id="u1",
            session_id="sess-1",
            user_prompt="I prefer concise CSV tables for billing.",
            llm_fn=demo_llm,
        )
        # Brand new Session 2
        turn2 = self.mgr.run_turn(
            user_id="u1",
            session_id="sess-2",
            user_prompt="Show billing tables",
            llm_fn=demo_llm,
        )
        self.assertEqual(turn2["payload"].immediate.recent_turns, ())
        self.assertEqual(len(turn2["payload"].evidence.long_term_memories), 1)

    def test_demo_runs_cleanly(self) -> None:
        out = run_context_demo()
        self.assertTrue(out["session1_was_compressed"])
        self.assertTrue(out["session1_history_summary_present"])
        self.assertEqual(out["session2_recent_turns_count"], 0)
        self.assertEqual(len(out["session2_recalled_memories"]), 1)


if __name__ == "__main__":
    unittest.main()
