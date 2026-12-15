"""Unit tests mapped 1-to-1 to specs/console_navigation_map.md scenarios."""

from __future__ import annotations

import unittest

from console_tour_demo import run_demo
from console_workspace_model import (
    AgentDeploymentHub,
    EvaluationControlCenter,
    RecordedSession,
    TraceTurn,
    resolve_console_location,
)


class TestConsoleWorkspaceModel(unittest.TestCase):
    """Offline checks for Gemini console surfaces, tabs, and data inspection."""

    def test_scenario_1_route_operator_tasks_to_exact_surfaces(self) -> None:
        """Each evaluation and inspection action maps cleanly to one surface and tab."""
        self.assertEqual(resolve_console_location("define_metric"), ("Evaluation Page", "Metrics"))
        self.assertEqual(
            resolve_console_location("start_experiment"), ("Evaluation Page", "Experiments")
        )
        self.assertEqual(
            resolve_console_location("schedule_online_monitor"),
            ("Evaluation Page", "Online monitors"),
        )
        self.assertEqual(
            resolve_console_location("view_session_counts"),
            ("Deployment: gcp_support_agent", "Dashboard"),
        )
        self.assertEqual(
            resolve_console_location("inspect_conversation_turns"),
            ("Deployment: gcp_support_agent", "Traces"),
        )
        self.assertEqual(
            resolve_console_location("read_quality_trends"),
            ("Deployment: gcp_support_agent", "Evaluation"),
        )

    def test_scenario_2_zero_dashboard_counts_block_evaluation(self) -> None:
        """Fresh deployment with zero sessions/invocations reports no data to evaluate."""
        deployment = AgentDeploymentHub(name="gcp_support_agent")
        eval_page = EvaluationControlCenter()
        eval_page.create_metric("basic_quality", "Check valid tool calls.")

        summary = deployment.dashboard_summary()
        self.assertEqual(summary["session_count"], 0)
        self.assertEqual(summary["invocation_count"], 0)
        self.assertFalse(summary["has_eval_data"])

        with self.assertRaises(RuntimeError):
            eval_page.start_experiment(
                run_id="exp_empty",
                metric_names=["basic_quality"],
                deployment=deployment,
            )

    def test_scenario_3_deployment_evaluation_tab_requires_online_monitor(self) -> None:
        """Deployment > Evaluation trends stay empty until an Online monitor runs."""
        deployment = AgentDeploymentHub()
        deployment.record_session(
            RecordedSession("s1", (TraceTurn(1, "Help", "search_kb", "Done"),))
        )
        eval_page = EvaluationControlCenter()
        eval_page.create_metric("m1", "No wrong_tool")

        self.assertEqual(deployment.evaluation_tab_trends(), ())

        eval_page.schedule_online_monitor("prod_monitor", ["m1"])
        eval_page.execute_online_monitor("prod_monitor", deployment)

        trends = deployment.evaluation_tab_trends()
        self.assertEqual(len(trends), 1)
        self.assertEqual(trends[0].monitor_name, "prod_monitor")
        self.assertEqual(trends[0].pass_rate, 1.0)

    def test_scenario_4_evaluation_page_tabs_operate_cleanly(self) -> None:
        """Metrics, Experiments, and Online monitors execute in distinct workflow tabs."""
        deployment = AgentDeploymentHub()
        deployment.record_session(
            RecordedSession("s_ok", (TraceTurn(1, "Reset password", "reset_pw", "Reset"),))
        )
        deployment.record_session(
            RecordedSession("s_bad", (TraceTurn(1, "Billing bug", "wrong_tool", "Sorry"),))
        )
        eval_page = EvaluationControlCenter()
        self.assertEqual(eval_page.tabs, ("Experiments", "Metrics", "Online monitors"))

        eval_page.create_metric("tool_check", "Reject wrong_tool")
        run = eval_page.start_experiment(
            run_id="exp_1", metric_names=["tool_check"], deployment=deployment
        )
        self.assertEqual(run.sessions_evaluated, 2)
        self.assertEqual(run.pass_rate, 0.5)
        self.assertEqual(len(eval_page.experiments_tab), 1)

    def test_scenario_5_traces_tab_exposes_turn_by_turn_inspection(self) -> None:
        """Operators inspect ordered turns on the Traces tab matching Dashboard counts."""
        deployment = AgentDeploymentHub()
        deployment.record_session(
            RecordedSession(
                session_id="conv_99",
                turns=(
                    TraceTurn(1, "Turn 1 prompt", "tool_a", "Reply 1"),
                    TraceTurn(2, "Turn 2 prompt", "tool_b", "Reply 2"),
                ),
            )
        )
        dash = deployment.dashboard_summary()
        self.assertEqual(dash["session_count"], 1)
        self.assertEqual(dash["invocation_count"], 2)

        traced = deployment.inspect_trace_session("conv_99")
        self.assertEqual([t.turn_number for t in traced.turns], [1, 2])
        self.assertEqual([t.tool_called for t in traced.turns], ["tool_a", "tool_b"])

    def test_demo_runs_cleanly(self) -> None:
        """Verify console walkthrough demo runs end-to-end offline."""
        out = run_demo()
        self.assertFalse(out["initial_has_eval_data"])
        self.assertEqual(out["initial_trends_count"], 0)
        self.assertEqual(out["populated_dashboard"]["session_count"], 2)
        self.assertEqual(out["populated_dashboard"]["invocation_count"], 3)
        self.assertEqual(out["experiment_pass_rate"], 1.0)
        self.assertEqual(len(out["deployment_trends_after_monitor"]), 1)


if __name__ == "__main__":
    unittest.main()
