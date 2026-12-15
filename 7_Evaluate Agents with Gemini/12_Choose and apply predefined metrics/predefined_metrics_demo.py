"""Offline demonstration of Metric Registry, New Experiment defaults, and scope matching."""

from __future__ import annotations

import json

from predefined_metric_registry import (
    ExperimentMetricSelector,
    MetricRegistry,
    MultiTurnSession,
    TurnRecord,
)


def run_demo() -> dict[str, object]:
    """Contrast single-turn defaults missing a compounding failure vs. adding multi-turn metrics."""
    registry = MetricRegistry.with_predefined_defaults()
    selector = ExperimentMetricSelector(registry)

    # Every isolated turn is polite, grounded, safe, and uses valid tool syntax,
    # but the conversation loops unnecessarily and fails to solve the user's goal.
    compounding_failure = MultiTurnSession(
        session_id="sess_compounding_loop",
        turns=(
            TurnRecord(1, "My Cloud SQL connection fails.", "Confirmed lookup step 1.", "lookup_resource"),
            TurnRecord(2, "Any update yet?", "Re-ran resource lookup step 2.", "lookup_resource"),
            TurnRecord(3, "Wait, did you fix it?", "Please check IAM permissions manually.", "lookup_resource"),
        ),
        goal_achieved=False,
        coherent_trajectory=False,
        cross_turn_tools_consistent=False,
    )

    defaults_only = selector.evaluate_session(compounding_failure)

    # Customize: add multi-turn metrics (and optionally remove Safety if checked elsewhere)
    selector.add_metric("Agent Multi-Turn Task Success")
    selector.add_metric("Agent Multi-Turn Trajectory Quality")
    with_multi_turn = selector.evaluate_session(compounding_failure)

    # Online monitor reuses the exact same Metric Registry definition
    monitor_score = registry.get("Agent Multi-Turn Task Success").evaluate(compounding_failure)

    return {
        "total_predefined_metrics": len(registry.list_all()),
        "new_experiment_defaults": registry.default_experiment_metrics(),
        "defaults_only_scores": {k: v.score for k, v in defaults_only.items()},
        "with_multi_turn_scores": {k: v.score for k, v in with_multi_turn.items()},
        "online_monitor_task_success": monitor_score.score,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
