"""Unit tests mapped 1-to-1 to specs/agent_eval_foundation.md."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import unittest

from agent_eval_foundation import (
    DeployedAgent,
    EvalCase,
    EvaluationSuite,
    QualityFlywheel,
    Session,
    ToolCall,
    conversation_flow_metric,
    tool_selection_and_params_metric,
    traditional_final_text_metric,
)
from cloud_support_flywheel_demo import run_demo


class TestAgentEvalFoundation(unittest.TestCase):
    """Verify core Gemini agent evaluation terminology, rules, and flywheel loop."""

    def test_scenario_1_path_grading_catches_tool_flaws_behind_fluent_text(self) -> None:
        """Fluent final answer passes traditional eval, while agent eval flags bad tool."""
        case = EvalCase(
            case_id="escalate_check",
            prompts=("Production outage!",),
            reference_answer="Your ticket #42 is escalated",
            expected_tools=(ToolCall.from_dict("escalate_ticket", {"priority": "high"}),),
        )

        sess_good = Session("s_good")
        sess_good.add_trace(
            user_input="Production outage!",
            tool_calls=[ToolCall.from_dict("escalate_ticket", {"priority": "high"})],
            model_response="Your ticket #42 is escalated.",
        )

        sess_bad = Session("s_bad")
        sess_bad.add_trace(
            user_input="Production outage!",
            tool_calls=[ToolCall.from_dict("close_ticket", {"priority": "low"})],
            model_response="Your ticket #42 is escalated.",
        )

        trad_metric = traditional_final_text_metric()
        agent_metric = tool_selection_and_params_metric()

        self.assertTrue(trad_metric.evaluate(case, sess_good).passed)
        self.assertTrue(trad_metric.evaluate(case, sess_bad).passed)
        self.assertTrue(agent_metric.evaluate(case, sess_good).passed)
        self.assertFalse(agent_metric.evaluate(case, sess_bad).passed)

    def test_scenario_2_metrics_required_before_experiment_or_monitor(self) -> None:
        """Experiments and online monitors raise RuntimeError with zero registered Metrics."""
        suite = EvaluationSuite()
        agent = DeployedAgent(agent_id="v0", instruction="base")
        case = EvalCase(
            case_id="c1",
            prompts=("hi",),
            reference_answer="Cloud documentation",
            expected_tools=(ToolCall.from_dict("search_kb", {"topic": "general"}),),
        )

        with self.assertRaises(RuntimeError):
            suite.run_experiment(experiment_id="exp_0", cases=[case], agent=agent)

        with self.assertRaises(RuntimeError):
            suite.run_online_monitor(monitor_id="mon_0", live_samples=[])

    def test_scenario_3_sessions_preserve_ordered_immutable_traces(self) -> None:
        """Multi-turn Session appends ordered frozen Trace objects per invocation."""
        agent = DeployedAgent(
            agent_id="support",
            instruction="strict_escalation check_quota_first",
            tool_policies={"escalate_ticket": {"priority": "high"}},
        )
        session = Session("multi_turn_1")
        t1 = agent.invoke(session, "Production outage P1")
        t2 = agent.invoke(session, "Also check my quota limit")

        self.assertEqual(len(session.traces), 2)
        self.assertEqual([t.turn_index for t in session.traces], [1, 2])
        self.assertEqual(session.traces[0].tool_calls[0].name, "escalate_ticket")
        self.assertEqual(session.traces[1].tool_calls[0].name, "lookup_quota")

        with self.assertRaises(FrozenInstanceError):
            t1.model_response = "tampered"  # type: ignore[misc]
        self.assertIs(session.traces[1], t2)

    def test_scenario_4_issue_clusters_group_recurring_failures(self) -> None:
        """Failures sharing the same root cause cluster together across EvalCases."""
        cases = [
            EvalCase(
                case_id="q1",
                prompts=("Check quota limit A",),
                reference_answer="quota allocation",
                expected_tools=(ToolCall.from_dict("lookup_quota", {"region": "us-central1"}),),
            ),
            EvalCase(
                case_id="q2",
                prompts=("Check quota limit B",),
                reference_answer="quota allocation",
                expected_tools=(ToolCall.from_dict("lookup_quota", {"region": "us-central1"}),),
            ),
        ]
        agent = DeployedAgent(agent_id="v0", instruction="missing quota region rule")
        suite = EvaluationSuite([tool_selection_and_params_metric()])
        report = suite.run_experiment(experiment_id="exp_clusters", cases=cases, agent=agent)

        self.assertEqual(report.pass_rate, 0.0)
        self.assertEqual(len(report.issue_clusters), 1)
        self.assertEqual(report.issue_clusters[0].root_cause, "bad_parameter")
        self.assertEqual(report.issue_clusters[0].affected_cases, ("q1", "q2"))

    def test_scenario_5_quality_flywheel_lap_improves_day_zero_agent(self) -> None:
        """Evaluate -> Analyze -> Optimize -> Re-evaluate improves pass_rate."""
        cases = [
            EvalCase(
                case_id="outage",
                prompts=("P1 outage",),
                reference_answer="escalated",
                expected_tools=(ToolCall.from_dict("escalate_ticket", {"priority": "high"}),),
            ),
            EvalCase(
                case_id="docs",
                prompts=("IAM docs",),
                reference_answer="Cloud documentation",
                expected_tools=(ToolCall.from_dict("search_kb", {"topic": "general"}),),
            ),
        ]
        agent = DeployedAgent(agent_id="day0", instruction="default")
        suite = EvaluationSuite(
            [
                tool_selection_and_params_metric(),
                conversation_flow_metric(),
            ]
        )
        flywheel = QualityFlywheel(suite)

        def fix_instructions(target: DeployedAgent, _report: object) -> None:
            target.instruction += " strict_escalation"
            target.tool_policies["escalate_ticket"] = {"priority": "high"}

        lap = flywheel.run_lap(agent=agent, cases=cases, optimizer=fix_instructions)
        self.assertEqual(lap.baseline_pass_rate, 0.5)
        self.assertEqual(lap.post_optimization_pass_rate, 1.0)
        self.assertEqual(lap.quality_delta, 0.5)
        self.assertEqual(lap.remaining_clusters, ())

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end Cloud Support triage demo completes offline."""
        result = run_demo()
        self.assertEqual(result["traditional_pass_rate"], 1.0)
        self.assertEqual(result["flywheel_lap_1"]["post_optimization_pass_rate"], 1.0)
        self.assertTrue(result["online_monitor"]["drift_detected"])


if __name__ == "__main__":
    unittest.main()
