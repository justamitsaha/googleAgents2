"""Unit tests mapped 1-to-1 to specs/trajectory-evaluation.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trajectory_eval_demo import build_sales_golden, run_demo  # noqa: E402
from trajectory_evaluator import (  # noqa: E402
    AgentTrajectory,
    ReActStep,
    evaluate_trajectory,
    prioritize_hill_climb_fixes,
)


class TrajectoryEvaluatorTests(unittest.TestCase):
    """Offline tests covering 7-step ReAct alignment, fragile recovery, loops, and prioritization."""

    def test_scenario_clean_seven_step_golden_trajectory(self) -> None:
        golden = build_sales_golden()
        traj = AgentTrajectory(
            trace_id="clean",
            query="Yesterday sales for A17",
            steps=(
                ReActStep(1, "thought", "Plan offset then lookup"),
                ReActStep(2, "action", "offset", tool_name="calculate_date_offset", tool_args={"days": 1}),
                ReActStep(3, "observation", "2026-01-26"),
                ReActStep(4, "thought", "Lookup item"),
                ReActStep(5, "action", "sales", tool_name="historical_sales", tool_args={"item_id": "A17", "date": "2026-01-26"}),
                ReActStep(6, "observation", "4882"),
                ReActStep(7, "final_answer", "4882 units"),
            ),
            final_answer="Sales were 4882 units.",
        )
        res = evaluate_trajectory(traj, golden)
        self.assertTrue(res["exact_action_match"])
        self.assertEqual(res["tool_precision"], 1.0)
        self.assertEqual(res["tool_recall"], 1.0)
        self.assertEqual(res["internal_error_rate"], 0.0)
        self.assertFalse(res["fragile_recovery"])

    def test_scenario_fragile_recovery_flagged_despite_valid_final_answer(self) -> None:
        golden = build_sales_golden()
        traj = AgentTrajectory(
            trace_id="fragile",
            query="Yesterday sales for A17",
            steps=(
                ReActStep(1, "action", "bad offset", tool_name="calculate_date_offset", tool_args={"days": -1}),
                ReActStep(2, "observation", "Error", had_error=True),
                ReActStep(3, "action", "retry offset", tool_name="calculate_date_offset", tool_args={"days": 1}),
                ReActStep(4, "action", "sales", tool_name="historical_sales", tool_args={"item_id": "A17", "date": "2026-01-26"}),
            ),
            final_answer="4882 units",
        )
        res = evaluate_trajectory(traj, golden)
        self.assertTrue(res["final_answer_correct"])
        self.assertFalse(res["exact_action_match"])
        self.assertGreater(res["internal_error_rate"], 0.0)
        self.assertTrue(res["fragile_recovery"])

    def test_scenario_exact_vs_in_order_subsequence_and_precision_recall(self) -> None:
        golden = build_sales_golden()
        traj = AgentTrajectory(
            trace_id="extra-step",
            query="Yesterday sales for A17",
            steps=(
                ReActStep(1, "action", "offset", tool_name="calculate_date_offset", tool_args={"days": 1}),
                ReActStep(2, "action", "extra", tool_name="check_catalog_status", tool_args={"item_id": "A17"}),
                ReActStep(3, "action", "sales", tool_name="historical_sales", tool_args={"item_id": "A17", "date": "2026-01-26"}),
            ),
            final_answer="4882 units",
        )
        res = evaluate_trajectory(traj, golden)
        self.assertFalse(res["exact_action_match"])
        self.assertEqual(res["in_order_golden_coverage"], 1.0)
        self.assertEqual(res["tool_recall"], 1.0)
        self.assertLess(res["tool_precision"], 1.0)

    def test_scenario_loop_stagnation_and_step_efficiency(self) -> None:
        golden = build_sales_golden()
        traj = AgentTrajectory(
            trace_id="loop",
            query="Yesterday sales",
            steps=(
                ReActStep(1, "action", "1", tool_name="calculate_date_offset", tool_args={"days": 1}),
                ReActStep(2, "action", "2", tool_name="calculate_date_offset", tool_args={"days": 1}),
                ReActStep(3, "action", "3", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ),
            final_answer="Failed",
        )
        res = evaluate_trajectory(traj, golden)
        self.assertTrue(res["loop_stagnation_detected"])
        self.assertLess(res["step_efficiency"], 1.0)

    def test_scenario_categorizes_and_ranks_hill_climb_priorities(self) -> None:
        golden = build_sales_golden()
        tool_err_1 = AgentTrajectory(
            "e1", "q",
            (ReActStep(1, "action", "wrong", tool_name="bad_tool"), ReActStep(2, "observation", "err", had_error=True)),
            "Sorry",
        )
        tool_err_2 = AgentTrajectory(
            "e2", "q",
            (ReActStep(1, "action", "wrong2", tool_name="bad_tool"), ReActStep(2, "observation", "err", had_error=True)),
            "Sorry",
        )
        loop_1 = AgentTrajectory(
            "l1", "q",
            (
                ReActStep(1, "action", "1", tool_name="calculate_date_offset", tool_args={"days": 1}),
                ReActStep(2, "action", "2", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ),
            "Sorry",
        )
        ranked = prioritize_hill_climb_fixes([tool_err_1, tool_err_2, loop_1], golden)
        self.assertEqual(ranked[0]["category"], "tool_misuse")
        self.assertEqual(ranked[0]["count"], 2)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertTrue(summary["clean_exact_match"])
        self.assertFalse(summary["clean_fragile_recovery"])
        self.assertTrue(summary["fragile_final_answer_ok"])
        self.assertTrue(summary["fragile_recovery_flagged"])
        self.assertTrue(summary["loop_stagnation_flagged"])
        self.assertGreater(len(summary["hill_climb_priorities"]), 0)


if __name__ == "__main__":
    unittest.main()
