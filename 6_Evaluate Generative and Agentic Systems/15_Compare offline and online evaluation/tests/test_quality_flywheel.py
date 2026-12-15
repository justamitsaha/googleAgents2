"""Unit tests mapped 1-to-1 to specs/offline-online-flywheel.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quality_flywheel import (  # noqa: E402
    AgentBuild,
    GoldenCase,
    OfflineEvaluationGate,
    OnlineTelemetryRecord,
    QualityFlywheel,
)
from quality_flywheel_demo import _sample_arm, run_demo  # noqa: E402


class QualityFlywheelTests(unittest.TestCase):
    """Offline tests covering offline gatekeeping, PII-safe flywheel extraction, and A/B convergence."""

    def test_scenario_offline_gate_blocks_unverified_production_rollout(self) -> None:
        gate = OfflineEvaluationGate(min_pass_rate=0.90)
        flywheel = QualityFlywheel()
        suite = [GoldenCase("c1", "sig1", "Apply promo", "promo_logic")]
        weak = AgentBuild("v_untested", frozenset({"basic_qa"}))

        report = gate.evaluate(weak, suite)
        self.assertFalse(report["passed"])
        with self.assertRaises(PermissionError):
            flywheel.require_offline_pass_before_deploy(report)

    def test_scenario_captures_failures_redacts_pii_and_deduplicates_golden_set(self) -> None:
        flywheel = QualityFlywheel(max_normal_turns=6)
        logs = [
            OnlineTelemetryRecord(
                "s1", "v1", "Help alice@cymbal.example with bundle", 10, -0.3, True, False, True, False,
                failure_signature="bundle_bug", required_capability="bundle_math",
            ),
            OnlineTelemetryRecord(
                "s2", "v1", "Help bob@cymbal.example with bundle", 11, -0.2, True, False, True, False,
                failure_signature="bundle_bug", required_capability="bundle_math",
            ),
            OnlineTelemetryRecord(
                "s3", "v1", "Normal status check", 2, 0.8, False, True, False, True,
            ),
        ]
        flagged = flywheel.capture_online_failures(logs)
        self.assertEqual(len(flagged), 2)

        golden: list[GoldenCase] = []
        res = flywheel.extract_and_add_to_offline(flagged, golden)
        self.assertEqual(res["added_count"], 1)  # Deduplicated duplicate bundle_bug!
        self.assertNotIn("alice@cymbal.example", golden[0].query)
        self.assertIn("[REDACTED_EMAIL]", golden[0].query)

    def test_scenario_blindspot_exposed_and_hill_climbed_offline(self) -> None:
        gate = OfflineEvaluationGate(min_pass_rate=0.90)
        golden = [GoldenCase("g1", "std", "Normal query", "standard_qa")]
        v1 = AgentBuild("v1", frozenset({"standard_qa"}))
        self.assertTrue(gate.evaluate(v1, golden)["passed"])

        golden.append(GoldenCase("g2", "edge", "Edge query", "edge_tool"))
        self.assertEqual(gate.evaluate(v1, golden)["pass_rate"], 0.5)

        v2 = AgentBuild("v2", frozenset({"standard_qa", "edge_tool"}))
        self.assertEqual(gate.evaluate(v2, golden)["pass_rate"], 1.0)
        self.assertTrue(gate.evaluate(v2, golden)["passed"])

    def test_scenario_ab_rollout_waits_for_sufficient_sample_before_verdict(self) -> None:
        flywheel = QualityFlywheel()
        early = flywheel.verify_online_ab_rollout(
            control_records=_sample_arm("v1", 5, conv_every=2, esc_every=None),
            treatment_records=_sample_arm("v2", 5, conv_every=2, esc_every=None),
            min_samples_per_arm=20,
        )
        self.assertEqual(early["status"], "collecting_traffic")
        self.assertFalse(early["ready_to_decide"])

        mature = flywheel.verify_online_ab_rollout(
            control_records=_sample_arm("v1", 25, conv_every=5, esc_every=5),
            treatment_records=_sample_arm("v2", 25, conv_every=2, esc_every=25),
            min_samples_per_arm=20,
        )
        self.assertTrue(mature["ready_to_decide"])
        self.assertEqual(mature["status"], "verified_winner")
        self.assertTrue(mature["deploy_treatment"])
        self.assertGreater(mature["conversion_lift"], 0.0)
        self.assertLessEqual(mature["escalation_delta"], 0.0)

    def test_scenario_quality_flywheel_convergence_end_to_end(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["v1_initial_offline_pass_rate"], 1.0)
        self.assertEqual(summary["v1_exposed_blindspot_pass_rate"], 0.6667)
        self.assertTrue(summary["v1_redeploy_blocked"])
        self.assertEqual(summary["v2_hill_climbed_offline_pass_rate"], 1.0)
        self.assertEqual(summary["early_ab_status"], "collecting_traffic")
        self.assertTrue(summary["mature_ab_result"]["deploy_treatment"])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertIn("[REDACTED_EMAIL]", summary["sanitized_added_query"])
        self.assertEqual(summary["enrich_added_count"], 1)


if __name__ == "__main__":
    unittest.main()
