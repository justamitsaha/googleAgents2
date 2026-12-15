"""Unit tests mapped 1-to-1 to specs/eval-driven-development.md Gherkin scenarios."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edd_lifecycle import (  # noqa: E402
    EvaluationRunMetrics,
    KpiGoal,
    PreLaunchGate,
    ProductionInteractionLog,
    ProductionMonitor,
    build_kpi_capability_plan,
    compare_hill_climb,
    recommended_evaluator_strategy,
)
from edd_walkthrough_demo import run_demo  # noqa: E402


class EddLifecycleTests(unittest.TestCase):
    """Offline tests covering all 6 EDD stages, hill climbing, telemetry, and feedback loops."""

    def _load_plan(self) -> dict[str, object]:
        return json.loads((ROOT / "configs" / "prelaunch_plan.json").read_text(encoding="utf-8"))

    def test_scenario_map_kpi_to_measurable_capabilities(self) -> None:
        kpi = KpiGoal(**self._load_plan()["organizational_kpi"])
        mapped = build_kpi_capability_plan(kpi)
        self.assertEqual(
            set(mapped["mapped_metrics"]),
            {"return_f1", "refund_mae", "handoff_precision", "helpfulness_score", "guardrail_pass_rate"},
        )

    def test_scenario_prelaunch_gate_enforces_guardrails_and_thresholds(self) -> None:
        gate = PreLaunchGate(self._load_plan()["thresholds"])
        baseline = EvaluationRunMetrics(
            version="v1",
            return_f1=0.92,
            refund_mae=0.30,
            handoff_precision=0.72,
            helpfulness_score=4.3,
            passed_guardrails=20,
            total_guardrails=20,
        )
        res = gate.evaluate(baseline)
        self.assertFalse(res.ready_for_launch)
        self.assertEqual(len(res.blockers), 1)
        self.assertIn("handoff_precision", res.blockers[0])

    def test_scenario_hill_climb_accepts_clean_gain_and_blocks_regression(self) -> None:
        baseline = EvaluationRunMetrics(
            version="v1",
            return_f1=0.90,
            refund_mae=0.40,
            handoff_precision=0.72,
            helpfulness_score=4.2,
            passed_guardrails=20,
            total_guardrails=20,
        )
        v2 = EvaluationRunMetrics(
            version="v2",
            return_f1=0.93,
            refund_mae=0.25,
            handoff_precision=0.93,
            helpfulness_score=4.5,
            passed_guardrails=20,
            total_guardrails=20,
        )
        ok_diff = compare_hill_climb(baseline, v2)
        self.assertTrue(ok_diff["accepted_hill_climb"])
        self.assertGreater(ok_diff["deltas"]["handoff_precision_delta"], 0.2)

        v3_regressed = EvaluationRunMetrics(
            version="v3",
            return_f1=0.94,
            refund_mae=0.25,
            handoff_precision=0.94,
            helpfulness_score=4.8,
            passed_guardrails=19,  # 1 guardrail regression!
            total_guardrails=20,
        )
        bad_diff = compare_hill_climb(v2, v3_regressed)
        self.assertFalse(bad_diff["accepted_hill_climb"])
        self.assertEqual(bad_diff["regressions"], ["guardrail_pass_rate"])

    def test_scenario_production_telemetry_and_golden_failure_feedback(self) -> None:
        monitor = ProductionMonitor(max_correction_rate=0.15)
        logs = [
            ProductionInteractionLog(f"p-{i}", f"Prompt {i}", rep_overrode_bot=(i <= 4), low_csat_or_escalated=(i <= 4))
            for i in range(1, 11)
        ]
        tel = monitor.analyze_telemetry(logs)
        self.assertEqual(tel["agent_correction_rate"], 0.4)
        self.assertTrue(tel["re_evaluate_alert"])

        golden: list[dict[str, str]] = []
        added1 = monitor.feed_failures_to_golden_set(golden, tel["candidate_failures"])
        added2 = monitor.feed_failures_to_golden_set(golden, tel["candidate_failures"])
        self.assertEqual(added1, 4)
        self.assertEqual(added2, 0)  # Deduplicated!
        self.assertEqual(len(golden), 4)

    def test_scenario_evaluator_shifts_across_lifecycle_phases(self) -> None:
        self.assertEqual(recommended_evaluator_strategy("design")["mode"], "vibe_check")
        self.assertTrue(recommended_evaluator_strategy("evaluate")["heavy_llm_judge_per_event"])
        self.assertFalse(recommended_evaluator_strategy("deploy_monitor")["heavy_llm_judge_per_event"])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertFalse(summary["baseline_ready"])
        self.assertTrue(summary["tuned_ready"])
        self.assertTrue(summary["accepted_hill_climb"])
        self.assertTrue(summary["prod_re_evaluate_alert"])
        self.assertEqual(summary["new_golden_cases_added"], 2)
        self.assertFalse(summary["deploy_evaluator_heavy_judge"])


if __name__ == "__main__":
    unittest.main()
