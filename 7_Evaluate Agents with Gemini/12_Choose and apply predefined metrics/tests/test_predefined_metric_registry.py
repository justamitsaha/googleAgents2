"""Unit tests mapped 1-to-1 to specs/predefined_metric_registry.md scenarios."""

from __future__ import annotations

import unittest

from predefined_metric_registry import (
    ExperimentMetricSelector,
    MetricDefinition,
    MetricRegistry,
    MultiTurnSession,
    Rubric,
    TurnRecord,
)
from predefined_metrics_demo import run_demo


class TestPredefinedMetricRegistry(unittest.TestCase):
    """Offline tests for Rubrics, Metrics, MetricRegistry, and single vs. multi-turn scope."""

    def test_scenario_1_metric_aggregates_pass_fail_rubrics(self) -> None:
        """Metric score averages individual pass/fail Rubric outcomes."""
        custom_metric = MetricDefinition(
            name="EscalationCompleteness",
            scope="multi_turn",
            description="Checks two binary rubrics.",
            managed_by="custom",
            rubrics=(
                Rubric("grounded", "Grounded check", lambda s: s.turns[0].grounded),
                Rubric("goal_done", "Goal achieved check", lambda s: s.goal_achieved),
            ),
        )
        session = MultiTurnSession(
            session_id="s1",
            turns=(TurnRecord(1, "Hi", "Hello", "none", grounded=True),),
            goal_achieved=False,
        )
        res = custom_metric.evaluate(session)
        self.assertEqual(res.score, 0.5)
        self.assertEqual(res.rubric_verdicts, (("grounded", True), ("goal_done", False)))

    def test_scenario_2_registry_preloads_7_predefined_and_4_defaults(self) -> None:
        """Fresh registry holds 7 Google predefined metrics and 4 single-turn defaults."""
        reg = MetricRegistry.with_predefined_defaults()
        all_metrics = reg.list_all()
        defaults = reg.default_experiment_metrics()

        self.assertEqual(len(all_metrics), 7)
        self.assertEqual(
            defaults,
            [
                "Agent Final Response Quality",
                "Agent Hallucination",
                "Agent Tool Use Quality",
                "Safety",
            ],
        )

    def test_scenario_3_single_turn_misses_compounding_multi_turn_failure(self) -> None:
        """Single-turn defaults score 1.0 while multi-turn metrics expose unachieved goal."""
        reg = MetricRegistry.with_predefined_defaults()
        selector = ExperimentMetricSelector(reg)
        session = MultiTurnSession(
            session_id="looping_conv",
            turns=(
                TurnRecord(1, "P1 outage", "Looking up...", "lookup_resource"),
                TurnRecord(2, "Status?", "Still looking...", "lookup_resource"),
            ),
            goal_achieved=False,
            coherent_trajectory=False,
            cross_turn_tools_consistent=False,
        )

        single_only = selector.evaluate_session(session)
        self.assertTrue(all(r.score == 1.0 for r in single_only.values()))

        selector.add_metric("Agent Multi-Turn Task Success")
        selector.add_metric("Agent Multi-Turn Trajectory Quality")
        with_multi = selector.evaluate_session(session)
        self.assertEqual(with_multi["Agent Multi-Turn Task Success"].score, 0.0)
        self.assertEqual(with_multi["Agent Multi-Turn Trajectory Quality"].score, 0.0)

    def test_scenario_4_customize_add_and_remove_experiment_metrics(self) -> None:
        """Selector allows adding multi-turn metrics and removing default ones."""
        reg = MetricRegistry.with_predefined_defaults()
        selector = ExperimentMetricSelector(reg)

        selector.remove_metric("Safety")
        selector.add_metric("Agent Multi-Turn Task Success")

        self.assertNotIn("Safety", selector.selected_names)
        self.assertIn("Agent Multi-Turn Task Success", selector.selected_names)
        self.assertEqual(len(selector.selected_names), 4)

    def test_scenario_5_registry_metrics_reused_consistently_across_eval_and_monitor(self) -> None:
        """Offline experiment selector and online monitor read identical MetricDefinitions."""
        reg = MetricRegistry.with_predefined_defaults()
        session = MultiTurnSession(
            session_id="reuse_check",
            turns=(TurnRecord(1, "Check", "Verified.", "check_status"),),
            goal_achieved=True,
        )

        offline_selector = ExperimentMetricSelector(reg)
        offline_selector.add_metric("Agent Multi-Turn Task Success")
        offline_score = offline_selector.evaluate_session(session)["Agent Multi-Turn Task Success"].score
        monitor_score = reg.get("Agent Multi-Turn Task Success").evaluate(session).score

        self.assertEqual(offline_score, monitor_score)

    def test_demo_runs_cleanly(self) -> None:
        """Verify predefined metrics demo executes cleanly offline."""
        out = run_demo()
        self.assertEqual(out["total_predefined_metrics"], 7)
        self.assertEqual(len(out["new_experiment_defaults"]), 4)
        self.assertEqual(out["defaults_only_scores"]["Agent Final Response Quality"], 1.0)
        self.assertEqual(out["with_multi_turn_scores"]["Agent Multi-Turn Task Success"], 0.0)
        self.assertEqual(out["online_monitor_task_success"], 0.0)


if __name__ == "__main__":
    unittest.main()
