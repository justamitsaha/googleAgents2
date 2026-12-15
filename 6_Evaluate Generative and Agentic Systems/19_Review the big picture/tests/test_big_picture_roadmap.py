"""Unit tests mapping 1-to-1 to specs/end_to_end_eval_roadmap.md scenarios."""

from __future__ import annotations

import unittest

from big_picture_demo import run_demo
from big_picture_roadmap import (
    EvalCandidate,
    EvaluationRoadmapTracker,
    QualityFlywheel,
    ThreeTierEvaluatorFunnel,
    build_audience_reports,
    evaluate_enterprise_viability,
)


class TestEndToEndEvalRoadmap(unittest.TestCase):
    """Offline tests for the 9-step evaluation roadmap and enterprise principles."""

    def test_scenario_1_ordered_nine_step_progression_and_calibration_guard(self) -> None:
        """Step 6 scaled autorating fails without Step 3 + Step 5 calibration; Steps 1-9 reach 9/9."""
        tracker = EvaluationRoadmapTracker()
        tracker.complete_step(1)
        tracker.complete_step(2)

        with self.assertRaises(RuntimeError):
            tracker.run_scaled_autorater(["uncalibrated_case"])

        tracker.complete_step(3, human_gold_count=25)
        tracker.complete_step(4)
        tracker.complete_step(5, rubric_agreement=0.85)
        tracker.complete_step(6)
        self.assertEqual(len(tracker.run_scaled_autorater(["case_a", "case_b"])), 2)

        tracker.complete_step(7)
        tracker.complete_step(8)
        tracker.complete_step(9)
        self.assertEqual(tracker.progress_ratio(), "9/9")

    def test_scenario_2_three_tier_funnel_saves_autorater_calls(self) -> None:
        """Tier-1 deterministic bounds and PII regex reject invalid candidates before Tier 3."""
        calls: list[str] = []

        def fake_autorater(candidate: EvalCandidate) -> float:
            calls.append(candidate.candidate_id)
            return 0.92

        funnel = ThreeTierEvaluatorFunnel(max_tokens=20, autorater_fn=fake_autorater)
        candidates = [
            EvalCandidate("ok", "Short valid answer."),
            EvalCandidate("pii", "User SSN is 123-45-6789."),
            EvalCandidate("long", "token " * 30),
            EvalCandidate("empty", "   "),
        ]

        summary = funnel.evaluate_batch(candidates)
        self.assertEqual(summary.total_candidates, 4)
        self.assertEqual(summary.tier1_rejected, 3)
        self.assertEqual(summary.autorater_calls, 1)
        self.assertEqual(calls, ["ok"])
        self.assertEqual(summary.passed_count, 1)

    def test_scenario_3_separate_stakeholder_and_engineering_reports(self) -> None:
        """Stakeholder summary stays executive while engineering tracks trajectory/tool failures."""
        funnel = ThreeTierEvaluatorFunnel(max_tokens=50)
        summary = funnel.evaluate_batch(
            [
                EvalCandidate("good", "Refund processed cleanly."),
                EvalCandidate("tool_err", "Failed while calling crm_lookup.", ("crm_lookup",), "crm_lookup"),
                EvalCandidate("pii_err", "Email leak test@example.com", ("respond",)),
            ]
        )
        viability = evaluate_enterprise_viability(
            accuracy=0.94,
            latency_ms=800,
            max_latency_ms=2000,
            monthly_cost_usd=300.0,
            monthly_value_usd=1800.0,
        )
        reports = build_audience_reports(summary, viability)

        self.assertIn("overall_pass_rate", reports["stakeholder"])
        self.assertIn("roi_summary", reports["stakeholder"])
        self.assertNotIn("tool_failure_breakdown", reports["stakeholder"])
        self.assertEqual(reports["engineering"]["tool_failure_breakdown"], {"crm_lookup": 1})
        self.assertEqual(reports["engineering"]["trajectory_failure_ids"], ["tool_err"])
        self.assertEqual(reports["engineering"]["autorater_calls_saved"], 1)

    def test_scenario_4_enterprise_viability_accuracy_latency_roi_tradeoffs(self) -> None:
        """Accurate but slow model fails SLA; balanced accuracy/latency/cost passes viability."""
        slow_case = evaluate_enterprise_viability(
            accuracy=0.96,
            latency_ms=3500,
            max_latency_ms=2000,
            monthly_cost_usd=500.0,
            monthly_value_usd=2000.0,
        )
        self.assertFalse(slow_case.viable)
        self.assertIn("latency_exceeds_sla", slow_case.failed_gates)

        balanced_case = evaluate_enterprise_viability(
            accuracy=0.95,
            latency_ms=900,
            max_latency_ms=2000,
            monthly_cost_usd=400.0,
            monthly_value_usd=2000.0,
        )
        self.assertTrue(balanced_case.viable)
        self.assertEqual(balanced_case.net_monthly_value_usd, 1600.0)
        self.assertEqual(balanced_case.failed_gates, ())

    def test_scenario_5_phased_rollout_and_synthetic_flywheel_growth(self) -> None:
        """Step 8 synthetic gaps + Step 9 production rollout traces expand regression coverage."""
        flywheel = QualityFlywheel()
        added = flywheel.simulate_edge_cases(["cold_start_new_tenant", "pii_boundary_case"])
        self.assertEqual(added, 2)

        phase1 = flywheel.deploy_phase(
            traffic_percent=10,
            observed_failure_traces=["prod_timeout_trace"],
        )
        phase2 = flywheel.deploy_phase(
            traffic_percent=50,
            observed_failure_traces=["prod_timeout_trace", "prod_tool_schema_mismatch"],
        )

        self.assertEqual(phase1["total_regression_cases"], 3)
        self.assertEqual(phase2["new_cases_added"], 1)
        self.assertEqual(phase2["total_regression_cases"], 4)

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end demo script finishes all 9 steps and passes key assertions."""
        output = run_demo()
        self.assertEqual(output["roadmap_progress"], "9/9")
        self.assertTrue(output["premature_scaling_blocked"])
        self.assertEqual(output["funnel_tier1_rejected"], 2)
        self.assertEqual(output["funnel_autorater_calls"], 3)
        self.assertFalse(output["slow_viable"])
        self.assertTrue(output["viable_release"])
        self.assertEqual(output["flywheel"]["ga_total_cases"], 4)


if __name__ == "__main__":
    unittest.main()
