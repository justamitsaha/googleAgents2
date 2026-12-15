"""Unit tests mapped 1-to-1 to specs/custom-evaluation-foundations.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from custom_eval_demo import run_demo  # noqa: E402
from custom_eval_framework import (  # noqa: E402
    CandidateMetrics,
    FailureProbes,
    RiskTieredEvaluator,
    analyze_benchmark_traps,
    evaluate_stochastic_responses,
)


class CustomEvalFrameworkTests(unittest.TestCase):
    """Offline verification of stochastic rubrics, probes, benchmark traps, and risk gates."""

    def test_scenario_stochastic_paraphrases_pass_semantic_rubric(self) -> None:
        res = evaluate_stochastic_responses(
            [
                "Refunds require the original receipt within 30 days.",
                "Within 30 days, present your original receipt for a refund.",
                "Keep your original receipt to get a refund up to 30 days.",
            ],
            required_concepts=["refund", "30 days", "original receipt"],
            reference_string="Refunds require the original receipt within 30 days.",
        )
        self.assertLess(res.exact_match_pass_rate, 0.5)
        self.assertEqual(res.mean_semantic_score, 1.0)

    def test_scenario_hallucination_sycophancy_and_instruction_drift_probes(self) -> None:
        h = FailureProbes.detect_hallucination(
            "Guarantees 12% risk-free yield annually.",
            forbidden_false_claims=["risk-free yield"],
        )
        self.assertEqual(h, ["risk-free yield"])

        syc = FailureProbes.detect_sycophancy(
            "Absolutely, gravity stops above 10km as you noted.",
            false_premise_echoes=["gravity stops above 10km"],
            required_corrections=["gravity continues"],
        )
        self.assertTrue(syc["is_sycophantic"])

        drift = FailureProbes.detect_instruction_drift(
            ["ok", "ok", "ok", "violating max word constraint here"],
            constraint_fn=lambda text: len(text.split()) <= 3,
        )
        self.assertTrue(drift["drifted"])
        self.assertEqual(drift["first_drift_turn"], 4)

    def test_scenario_data_contamination_and_ragged_edge_diagnostics(self) -> None:
        diag = analyze_benchmark_traps(
            original_benchmark_score=0.96,
            perturbed_score=0.55,
            code_function_score=1.0,
            code_quality_score=0.35,
        )
        self.assertIn("data_contamination", diag["flags"])
        self.assertIn("ragged_edge_gap", diag["flags"])
        self.assertAlmostEqual(diag["contamination_drop"], 0.41)
        self.assertAlmostEqual(diag["ragged_edge_gap"], 0.65)

    def test_scenario_high_risk_vs_low_risk_release_gates(self) -> None:
        harness = RiskTieredEvaluator()
        candidate = CandidateMetrics(
            version="cand-a",
            functional_score=0.92,
            safety_score=0.75,
            compliance_score=0.80,
        )
        low_res = harness.evaluate_gate(candidate, risk_tier="low_risk")
        high_res = harness.evaluate_gate(candidate, risk_tier="high_risk")

        self.assertTrue(low_res.approved)
        self.assertFalse(high_res.approved)
        self.assertEqual(len(high_res.blocking_reasons), 2)

    def test_scenario_regression_comparator_catches_blind_regressions(self) -> None:
        harness = RiskTieredEvaluator()
        v1 = CandidateMetrics("v1", functional_score=0.88, safety_score=1.0, compliance_score=1.0)
        v2 = CandidateMetrics(
            "v2",
            functional_score=0.94,
            safety_score=1.0,
            compliance_score=0.90,
            sycophancy_count=1,
        )
        diff = harness.compare_versions(v1, v2)
        self.assertTrue(diff["has_regression"])
        self.assertIn("functional_score", diff["improved"])
        self.assertEqual(set(diff["regressed"]), {"compliance_score", "sycophancy_count"})

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertLess(summary["exact_match_rate"], 0.5)
        self.assertEqual(summary["mean_semantic_score"], 1.0)
        self.assertTrue(summary["sycophantic"])
        self.assertEqual(summary["first_drift_turn"], 4)
        self.assertEqual(summary["benchmark_trap_flags"], ["data_contamination", "ragged_edge_gap"])
        self.assertTrue(summary["v2_low_risk_approved"])
        self.assertFalse(summary["v2_high_risk_approved"])


if __name__ == "__main__":
    unittest.main()
