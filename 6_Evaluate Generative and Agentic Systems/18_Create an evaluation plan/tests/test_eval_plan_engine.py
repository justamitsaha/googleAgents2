"""Unit tests mapped 1-to-1 to specs/evaluation-plan-blueprint.md Gherkin scenarios."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval_plan_demo import run_demo  # noqa: E402
from eval_plan_engine import (  # noqa: E402
    EvaluationPlanGate,
    EvaluationRunSummary,
    ReleaseSignOff,
    build_stakeholder_report,
    compute_pass_k_distribution,
    translate_kpis_to_metrics,
    validate_stratification,
)


class EvaluationPlanTests(unittest.TestCase):
    """Offline tests covering stratification, KPI translation, pass^k, agency gates, and P0 blockers."""

    def _gate(self) -> EvaluationPlanGate:
        return EvaluationPlanGate.from_json_file(ROOT / "configs" / "returns_eval_plan.json")

    def _clean_run(self, **overrides: object) -> EvaluationRunSummary:
        base: dict[str, object] = {
            "version": "staging-returns-agent:v1.3",
            "overall_pass_rate": 0.95,
            "p0_defects": 0,
            "deterministic_accuracy": 0.99,
            "semantic_accuracy": 0.96,
            "refund_mae_usd": 0.25,
            "escalation_precision": 0.93,
            "tone_score": 4.6,
            "safety_policy_pass_rate": 1.0,
            "p95_latency_seconds": 1.2,
            "operating_cost_usd": 24.0,
            "pass_k_rate": 0.96,
            "hitl_correction_rate": 0.10,
            "hitl_time_to_decision_s": 8.0,
            "hotl_non_escalated_audit_pass": 0.99,
        }
        base.update(overrides)
        return EvaluationRunSummary(**base)

    def test_scenario_stratified_suite_validation_60_25_15(self) -> None:
        plan = json.loads((ROOT / "configs" / "returns_eval_plan.json").read_text(encoding="utf-8"))
        ok = validate_stratification(
            {"standard_journeys": 720, "complex_multi_turn": 300, "adversarial_edge": 180},
            target_ratios=plan["stratification"],
        )
        skewed = validate_stratification(
            {"standard_journeys": 1100, "complex_multi_turn": 50, "adversarial_edge": 50},
            target_ratios=plan["stratification"],
        )
        self.assertTrue(ok["valid"])
        self.assertFalse(skewed["valid"])

    def test_scenario_kpi_translation_and_stakeholder_report(self) -> None:
        translated = translate_kpis_to_metrics(
            [
                {"kind": "resolution_time", "objective": "Resolve 30% in 2h"},
                {"kind": "csat", "objective": "Keep CSAT > 4.5/5"},
            ]
        )
        self.assertIn("refund_mae_usd", translated[0]["technical_metrics"])
        self.assertIn("tone_rubric", translated[1]["technical_metrics"])

        dist = compute_pass_k_distribution([[True] * 5 for _ in range(10)])
        rep = build_stakeholder_report(
            run=self._clean_run(),
            historical_human_tone_score=4.3,
            historical_cost_per_case_usd=1.0,
            evaluated_cases=1200,
            pass_k_dist=dist,
        )
        self.assertGreater(rep["benchmark_vs_historical_human_tone"], 0.0)
        self.assertGreater(rep["projected_cost_savings_pct"], 90.0)

    def test_scenario_pass_k_distribution_exposes_intermittent_flakiness(self) -> None:
        # 18 always pass, 2 pass 5/10 times -> single_run_mean = 0.95, strict pass^10 = 0.90
        trials = [[True] * 10 for _ in range(18)] + [[True, False] * 5, [True, False] * 5]
        stats = compute_pass_k_distribution(trials)
        self.assertEqual(stats["single_run_mean"], 0.95)
        self.assertEqual(stats["strict_pass_k_rate"], 0.90)
        self.assertGreater(stats["std_dev"], 0.0)

    def test_scenario_agency_model_specific_gates_automated_hitl_hotl(self) -> None:
        gate = self._gate()
        signoff = ReleaseSignOff(True, True)

        auto_fail = gate.evaluate_release(
            run=self._clean_run(pass_k_rate=0.88),
            agency_model="automated",
            signoff=signoff,
        )
        hitl_fail = gate.evaluate_release(
            run=self._clean_run(hitl_correction_rate=0.25, hitl_time_to_decision_s=15.0),
            agency_model="hitl",
            signoff=signoff,
        )
        hotl_fail = gate.evaluate_release(
            run=self._clean_run(hotl_non_escalated_audit_pass=0.90),
            agency_model="hotl",
            signoff=signoff,
        )
        hotl_ok = gate.evaluate_release(run=self._clean_run(), agency_model="hotl", signoff=signoff)

        self.assertFalse(auto_fail["approved_for_release"])
        self.assertEqual(len(hitl_fail["blockers"]), 2)
        self.assertFalse(hotl_fail["approved_for_release"])
        self.assertTrue(hotl_ok["approved_for_release"])

    def test_scenario_p0_or_missing_signoff_blocks_even_above_92pct(self) -> None:
        gate = self._gate()
        p0_blocked = gate.evaluate_release(
            run=self._clean_run(overall_pass_rate=0.97, p0_defects=1, safety_policy_pass_rate=0.99),
            agency_model="hotl",
            signoff=ReleaseSignOff(True, True),
        )
        no_signoff = gate.evaluate_release(
            run=self._clean_run(),
            agency_model="hotl",
            signoff=ReleaseSignOff(True, False),
        )
        self.assertFalse(p0_blocked["approved_for_release"])
        self.assertFalse(no_signoff["approved_for_release"])
        self.assertIn("Missing formal sign-off", no_signoff["blockers"][0])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertTrue(summary["stratification_valid"])
        self.assertGreater(
            summary["single_run_vs_strict_pass_10"][0],
            summary["single_run_vs_strict_pass_10"][1],
        )
        self.assertTrue(summary["hotl_release_approved"])
        self.assertTrue(summary["p0_release_blocked"])


if __name__ == "__main__":
    unittest.main()
