"""Offline demo exercising single-turn cluster pruning, skew auditing, and multi-turn shift simulation."""

from __future__ import annotations

import json

from synthetic_user_sim import (
    SimulatedUserAgent,
    SingleTurnSimulator,
    SyntheticDatasetAuditor,
    TargetReturnChatbot,
    UserSimulatorConfig,
    prune_overrepresented_clusters,
    run_user_simulation,
)


def run_demo() -> dict[str, object]:
    """Demonstrate single-turn diversity pruning + skew checks alongside multi-turn A17->B12 shift."""
    sim = SingleTurnSimulator()
    raw_batch = sim.generate_return_prompts(
        products=["wireless earbuds", "coffee maker", "running shoes", "desk lamp"],
        reasons=["defective battery", "defective hinge", "wrong size"],
        personas=["first_time_buyer", "impatient_customer", "gift_recipient"],
    )
    diversified = prune_overrepresented_clusters(raw_batch, max_per_cluster=2)
    adversarial = sim.generate_adversarial_probes()

    # Audit skewed return-heavy dataset vs balanced production target (50% return / 50% billing)
    auditor = SyntheticDatasetAuditor()
    skew_audit = auditor.audit(
        diversified + adversarial,
        expected_personas={"first_time_buyer", "impatient_customer", "gift_recipient"},
        target_workload_mix={"return": 0.50, "billing": 0.50},
    )

    # Multi-turn User Simulation: frustrated customer shifts from returning A17 to keeping A17 & returning B12
    user_cfg = UserSimulatorConfig(
        persona="frustrated_customer",
        goal="return",
        initial_item="A17",
        shifted_item="B12",
        shift_on_turn=2,
    )
    buggy_sim = run_user_simulation(SimulatedUserAgent(user_cfg), TargetReturnChatbot(update_state_on_shift=False))
    fixed_sim = run_user_simulation(SimulatedUserAgent(user_cfg), TargetReturnChatbot(update_state_on_shift=True))

    return {
        "raw_generated_count": len(raw_batch),
        "after_cluster_pruning_count": len(diversified),
        "adversarial_probe_count": len(adversarial),
        "pii_leaks": skew_audit["pii_leak_ids"],
        "workload_distribution_valid": skew_audit["workload_distribution_valid"],
        "safe_for_absolute_metrics": skew_audit["safe_for_absolute_system_metrics"],
        "buggy_bot_active_item": buggy_sim["final_active_item"],
        "buggy_bot_handled_shift": buggy_sim["state_shift_handled"],
        "fixed_bot_active_item": fixed_sim["final_active_item"],
        "fixed_bot_handled_shift": fixed_sim["state_shift_handled"],
        "fixed_bot_goal_completed": fixed_sim["goal_completed_on_shifted_item"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
