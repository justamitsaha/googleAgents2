"""Unit tests mapped to specs/context-cost-optimization.md."""

from __future__ import annotations

import unittest

from context_cost_optimizer import (
    CompactionStrategy,
    ContextualRetriever,
    ProgressiveDisclosureEngine,
    WorkflowStep,
)
from cost_benchmark_demo import run_benchmark_demo


class ContextCostOptimizationTests(unittest.TestCase):
    """Validates naive overflow/cost, compaction with pinned facts, progressive disclosure, and retrieval."""

    def test_scenario_naive_overflows_window_while_optimized_avoids_overflow(self) -> None:
        report = run_benchmark_demo()
        self.assertIsNotNone(report["naive"]["overflow_turn"])
        self.assertIsNone(report["optimized"]["overflow_turn"])
        self.assertGreater(report["token_reduction_pct"], 50.0)
        self.assertLess(report["optimized"]["total_cost_usd"], report["naive"]["total_cost_usd"])
        self.assertLess(report["optimized"]["avg_latency_ms"], report["naive"]["avg_latency_ms"])

    def test_scenario_compaction_caps_tokens_and_keeps_pinned_facts(self) -> None:
        turns = [f"Turn {i}: " + ("long message content " * 6) for i in range(12)]
        compactor = CompactionStrategy(history_cap_tokens=90, keep_recent_turns=2)
        res = compactor.compact(turns, pinned_facts=["order_id=ORD-900"])

        self.assertTrue(res["was_compacted"])
        self.assertLessEqual(res["tokens"], 90)
        self.assertIn("order_id=ORD-900", res["text"])

    def test_scenario_progressive_disclosure_unlocks_step2_only_after_step1(self) -> None:
        pd = ProgressiveDisclosureEngine(
            [
                WorkflowStep("step1", "STEP1_VERIFY_IDENTITY"),
                WorkflowStep("step2", "STEP2_PROCESS_REFUND"),
            ]
        )
        self.assertIn("STEP1_VERIFY_IDENTITY", pd.get_active_instructions())
        self.assertNotIn("STEP2_PROCESS_REFUND", pd.get_active_instructions())

        pd.advance()
        self.assertIn("STEP2_PROCESS_REFUND", pd.get_active_instructions())
        self.assertNotIn("STEP1_VERIFY_IDENTITY", pd.get_active_instructions())

    def test_scenario_contextual_retrieval_loads_only_matching_doc(self) -> None:
        kb = {f"policy_{i}": f"Unrelated internal rule {i}." for i in range(1, 10)}
        kb["customs_duty_fees"] = "Customs duty fees apply to international shipments."
        retriever = ContextualRetriever(kb)

        hits = retriever.lookup("Tell me about customs duty fees", top_k=1)
        self.assertEqual(len(hits), 1)
        self.assertIn("customs_duty_fees", hits[0])
        self.assertLess(len(hits[0]), len(retriever.preload_all_text()))


if __name__ == "__main__":
    unittest.main()
