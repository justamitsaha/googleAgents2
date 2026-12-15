"""Unit tests mapped 1-to-1 to specs/autorater-calibration.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from autorater_demo import run_demo  # noqa: E402
from autorater_pipeline import (  # noqa: E402
    BiasMitigatedAutorater,
    CandidateOutput,
    JudgeConfig,
    choose_evaluation_method,
    evaluate_self_consistency,
    run_calibration_workflow,
)


class AutoraterPipelineTests(unittest.TestCase):
    """Offline tests covering 5-step decision tree, bias mitigations, calibration, and self-consistency."""

    def test_scenario_five_step_decision_tree_and_anti_patterns(self) -> None:
        self.assertEqual(
            choose_evaluation_method(
                deterministic_checks_exhausted=True,
                long_term_prod_monitoring=True,
                scale_justifies_rubric=False,
                can_afford_human=True,
                human_timeline_feasible=True,
                task_kind="json_validation",
            ),
            "deterministic_checks",
        )
        self.assertEqual(
            choose_evaluation_method(
                deterministic_checks_exhausted=True,
                long_term_prod_monitoring=False,
                scale_justifies_rubric=False,
                can_afford_human=True,
                human_timeline_feasible=True,
            ),
            "one_time_evaluation",
        )
        self.assertEqual(
            choose_evaluation_method(
                deterministic_checks_exhausted=True,
                long_term_prod_monitoring=False,
                scale_justifies_rubric=True,
                can_afford_human=True,
                human_timeline_feasible=True,
            ),
            "human_computation",
        )
        self.assertEqual(
            choose_evaluation_method(
                deterministic_checks_exhausted=True,
                long_term_prod_monitoring=True,
                scale_justifies_rubric=True,
                can_afford_human=False,
                human_timeline_feasible=False,
            ),
            "autorater",
        )

    def test_scenario_position_swapping_neutralizes_slot_bias(self) -> None:
        cand_a = CandidateOutput("Exact summary A.", "gemini", base_quality=0.80)
        cand_b = CandidateOutput("Exact summary B.", "gemini", base_quality=0.80)

        judge = BiasMitigatedAutorater(JudgeConfig(use_position_swap=True))
        swapped = judge.compare_pairwise(cand_a, cand_b, slot1_bias=0.20)
        self.assertTrue(swapped["position_bias_detected"])
        self.assertEqual(swapped["order_winners"], {"AB": "A", "BA": "B"})
        self.assertEqual(swapped["final_winner"], "TIE")

    def test_scenario_verbosity_penalty_and_multi_model_panel(self) -> None:
        concise = CandidateOutput("Approved refund: $14.50.", "claude", base_quality=0.90)
        verbose_fluff = CandidateOutput(
            "Greetings! We truly appreciate every customer inquiry and want to assure you thoughtfully " * 2,
            "gemini",
            base_quality=0.65,
        )
        judge = BiasMitigatedAutorater(JudgeConfig(judge_families=("gemini", "claude", "gpt")))
        res = judge.compare_pairwise(concise, verbose_fluff, slot1_bias=0.05)
        self.assertEqual(res["final_winner"], "A")

    def test_scenario_five_step_calibration_and_nonzero_temperature_guard(self) -> None:
        with self.assertRaises(ValueError):
            JudgeConfig(temperature=0.0)

        blocked_human = run_calibration_workflow(
            dataset_ids=["1", "2", "3", "4"],
            human_agreement_score=0.50,
            human_consensus=["pass", "pass", "fail", "pass"],
            autorater_predictions=["pass", "pass", "fail", "pass"],
        )
        self.assertFalse(blocked_human["approved_for_scale"])
        self.assertEqual(blocked_human["stage_blocked"], "step_2_human_rubric_agreement")

        blocked_align = run_calibration_workflow(
            dataset_ids=["1", "2", "3", "4"],
            human_agreement_score=0.85,
            human_consensus=["pass", "pass", "fail", "pass"],
            autorater_predictions=["fail", "pass", "pass", "fail"],
            min_autorater_alignment=0.75,
        )
        self.assertFalse(blocked_align["approved_for_scale"])
        self.assertEqual(blocked_align["stage_blocked"], "step_4_alignment_check")

        approved = run_calibration_workflow(
            dataset_ids=["1", "2", "3", "4"],
            human_agreement_score=0.88,
            human_consensus=["pass", "pass", "fail", "pass"],
            autorater_predictions=["pass", "pass", "fail", "pass"],
        )
        self.assertTrue(approved["approved_for_scale"])
        self.assertEqual(approved["alignment_rate"], 1.0)

    def test_scenario_self_consistency_five_to_ten_runs_nonzero_temp(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_self_consistency(
                repeated_runs_per_item=[["pass"] * 6],
                temperature=0.0,
            )

        stable = evaluate_self_consistency(
            repeated_runs_per_item=[
                ["pass", "pass", "pass", "pass", "pass", "pass"],
                ["fail", "fail", "fail", "fail", "fail", "pass"],
            ],
            temperature=0.7,
        )
        self.assertTrue(stable["rubric_consistent"])

        unstable = evaluate_self_consistency(
            repeated_runs_per_item=[["pass", "fail", "pass", "fail", "pass", "fail"]],
            temperature=0.7,
        )
        self.assertFalse(unstable["rubric_consistent"])
        self.assertEqual(unstable["unstable_item_indices"], [0])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["routes"]["json_check"], "deterministic_checks")
        self.assertEqual(summary["routes"]["prod_monitoring"], "autorater")
        self.assertEqual(summary["position_swap_tie"]["final_winner"], "TIE")
        self.assertEqual(summary["concise_beats_bloated_winner"], "A")
        self.assertEqual(summary["calibration_blocked_low_human_irr"], "step_2_human_rubric_agreement")
        self.assertEqual(summary["calibration_approved_rate"], 1.0)
        self.assertTrue(summary["self_consistency"]["rubric_consistent"])


if __name__ == "__main__":
    unittest.main()
