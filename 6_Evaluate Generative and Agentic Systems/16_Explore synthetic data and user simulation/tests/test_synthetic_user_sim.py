"""Unit tests mapped 1-to-1 to specs/synthetic-and-user-simulation.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from synthetic_sim_demo import run_demo  # noqa: E402
from synthetic_user_sim import (  # noqa: E402
    SimulatedUserAgent,
    SingleTurnSimulator,
    SyntheticDatasetAuditor,
    SyntheticPrompt,
    TargetReturnChatbot,
    UserSimulatorConfig,
    prune_overrepresented_clusters,
    run_user_simulation,
)


class SyntheticAndUserSimTests(unittest.TestCase):
    """Offline tests verifying topic-cluster pruning, workload audit, and A17->B12 shifts."""

    def test_scenario_persona_generation_and_topic_cluster_pruning(self) -> None:
        sim = SingleTurnSimulator()
        raw = sim.generate_return_prompts(
            products=["headphones", "watch", "lamp", "chair"],
            reasons=["defective speaker", "defective strap", "wrong color"],
            personas=["first_time_buyer", "impatient_customer", "gift_recipient"],
        )
        # "defective" cluster has 8 items, "wrong" cluster has 4 -> cap 2 per cluster -> 4 items total
        pruned = prune_overrepresented_clusters(raw, max_per_cluster=2)
        self.assertEqual(len(raw), 12)
        self.assertEqual(len(pruned), 4)
        self.assertEqual(len({p.persona for p in pruned}), 3)

    def test_scenario_workload_distribution_skew_and_audit(self) -> None:
        auditor = SyntheticDatasetAuditor()
        skewed = [
            SyntheticPrompt(f"id-{i}", "ret", "first_time_buyer", "return", "Can I return shoes?")
            for i in range(9)
        ] + [
            SyntheticPrompt("id-b", "bill", "first_time_buyer", "billing", "Invoice check?")
        ]
        report = auditor.audit(
            skewed,
            expected_personas={"first_time_buyer", "impatient_customer"},
            target_workload_mix={"return": 0.5, "billing": 0.5},
        )
        self.assertFalse(report["workload_distribution_valid"])
        self.assertEqual(report["missing_personas"], ["impatient_customer"])
        self.assertFalse(report["safe_for_absolute_system_metrics"])

    def test_scenario_multi_turn_user_sim_handles_context_shift(self) -> None:
        cfg = UserSimulatorConfig(
            persona="frustrated_customer",
            goal="return",
            initial_item="A17",
            shifted_item="B12",
            shift_on_turn=2,
        )
        res = run_user_simulation(SimulatedUserAgent(cfg), TargetReturnChatbot(update_state_on_shift=True))
        self.assertTrue(res["state_shift_handled"])
        self.assertEqual(res["final_active_item"], "B12")
        self.assertTrue(res["goal_completed_on_shifted_item"])

    def test_scenario_catches_sticky_state_chatbot_ignoring_shift(self) -> None:
        cfg = UserSimulatorConfig(
            persona="frustrated_customer",
            goal="return",
            initial_item="A17",
            shifted_item="B12",
            shift_on_turn=2,
        )
        res = run_user_simulation(SimulatedUserAgent(cfg), TargetReturnChatbot(update_state_on_shift=False))
        self.assertFalse(res["state_shift_handled"])
        self.assertEqual(res["final_active_item"], "A17")
        self.assertFalse(res["goal_completed_on_shifted_item"])

    def test_scenario_cold_start_and_adversarial_probes_have_zero_pii(self) -> None:
        probes = SingleTurnSimulator.generate_adversarial_probes()
        audit = SyntheticDatasetAuditor().audit(
            probes,
            expected_personas={"impatient_customer", "first_time_buyer"},
            target_workload_mix={"adversarial": 1.0},
        )
        self.assertEqual(audit["pii_leak_ids"], [])
        self.assertEqual(audit["sample_count"], 2)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertLess(summary["after_cluster_pruning_count"], summary["raw_generated_count"])
        self.assertFalse(summary["workload_distribution_valid"])
        self.assertFalse(summary["buggy_bot_handled_shift"])
        self.assertTrue(summary["fixed_bot_handled_shift"])
        self.assertTrue(summary["fixed_bot_goal_completed"])


if __name__ == "__main__":
    unittest.main()
