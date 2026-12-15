"""Unit tests mapped 1-to-1 to specs/memory-evaluation.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval_suite_demo import run_demo  # noqa: E402
from memory_evaluator import (  # noqa: E402
    EvalCaseInput,
    MemoryEvalSuite,
    benchmark_generation_throughput,
    evaluate_generation_quality,
    evaluate_retrieval_performance,
    evaluate_task_success,
)


class MemoryEvaluatorTests(unittest.TestCase):
    """Offline tests covering Precision/Recall/F1, Recall@K/Latency, Task Judge, and Deltas."""

    def test_scenario_generation_precision_recall_f1(self) -> None:
        golden = ["Prefers window seat", "Peanut allergy", "Coding stack is Python"]
        generated = [
            "Prefers window seat",
            "Peanut allergy",
            "Noise one",
            "Noise two",
        ]
        metrics = evaluate_generation_quality(generated, golden)
        self.assertAlmostEqual(metrics.precision, 0.5)
        self.assertAlmostEqual(metrics.recall, 0.6667, places=4)
        self.assertAlmostEqual(metrics.f1, 0.5714, places=4)
        self.assertEqual(metrics.missed, ("Coding stack is Python",))
        self.assertEqual(len(metrics.spurious), 2)

    def test_scenario_retrieval_recall_at_k_and_latency_sla(self) -> None:
        fast = evaluate_retrieval_performance(
            ["Prefers window seat", "Peanut allergy", "Filler"],
            ["Prefers window seat", "Coding stack is Python"],
            latency_ms=120.0,
            k=2,
            latency_budget_ms=200.0,
        )
        self.assertAlmostEqual(fast.recall_at_k, 0.5)
        self.assertTrue(fast.within_latency_sla)

        slow = evaluate_retrieval_performance(
            ["Prefers window seat"],
            ["Prefers window seat"],
            latency_ms=280.0,
            k=3,
            latency_budget_ms=200.0,
        )
        self.assertEqual(slow.recall_at_k, 1.0)
        self.assertFalse(slow.within_latency_sla)

    def test_scenario_end_to_end_task_success_judge(self) -> None:
        no_mem = evaluate_task_success(
            "Booked a standard aisle flight meal.",
            ["window seat", "peanut"],
        )
        with_mem = evaluate_task_success(
            "Booked a window seat flight with a strict peanut-free meal.",
            ["window seat", "peanut"],
        )
        self.assertFalse(no_mem.passed)
        self.assertEqual(no_mem.score, 0.0)
        self.assertTrue(with_mem.passed)
        self.assertEqual(with_mem.score, 1.0)

    def test_scenario_baseline_vs_tuned_deltas_and_throughput(self) -> None:
        suite = MemoryEvalSuite()
        golden = ["Fact A", "Fact B"]
        base = suite.run_evaluation(
            run_label="base",
            generated_facts=["Fact A", "Noise"],
            golden_facts=golden,
            cases=[
                EvalCaseInput(
                    case_id="c1",
                    retrieved_top_k=["Fact A"],
                    expected_relevant=["Fact A", "Fact B"],
                    latency_ms=240.0,
                    agent_answer="Answer has Fact A only",
                    required_answer_facts=["Fact A", "Fact B"],
                )
            ],
        )
        tuned = suite.run_evaluation(
            run_label="tuned",
            generated_facts=["Fact A", "Fact B"],
            golden_facts=golden,
            cases=[
                EvalCaseInput(
                    case_id="c1",
                    retrieved_top_k=["Fact A", "Fact B"],
                    expected_relevant=["Fact A", "Fact B"],
                    latency_ms=90.0,
                    agent_answer="Answer has Fact A and Fact B",
                    required_answer_facts=["Fact A", "Fact B"],
                )
            ],
        )
        deltas = suite.compare_runs(base, tuned)
        self.assertGreater(deltas["f1_delta"], 0.0)
        self.assertGreater(deltas["recall_at_k_delta"], 0.0)
        self.assertGreater(deltas["task_success_delta"], 0.0)
        self.assertLess(deltas["p95_latency_delta_ms"], 0.0)

        tp = benchmark_generation_throughput(500, 2.0)
        self.assertEqual(tp.events_per_sec, 250.0)

    def test_scenario_handles_empty_inputs_safely(self) -> None:
        gen_empty = evaluate_generation_quality([], ["Fact A"])
        self.assertEqual((gen_empty.precision, gen_empty.recall, gen_empty.f1), (0.0, 0.0, 0.0))

        ret_empty = evaluate_retrieval_performance(["Fact A"], [], latency_ms=50.0, k=3)
        self.assertEqual(ret_empty.recall_at_k, 0.0)
        self.assertTrue(ret_empty.within_latency_sla)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertFalse(summary["baseline"]["all_within_latency_sla"])
        self.assertTrue(summary["tuned"]["all_within_latency_sla"])
        self.assertEqual(summary["tuned"]["f1"], 1.0)
        self.assertGreater(summary["improvement_deltas"]["f1_delta"], 0.0)
        self.assertEqual(summary["async_generation_events_per_sec"], 300.0)


if __name__ == "__main__":
    unittest.main()
