"""Offline demonstration using the Cloud Support triage agent example."""

from __future__ import annotations

import json

from agent_eval_foundation import (
    DeployedAgent,
    EvalCase,
    EvaluationSuite,
    ExperimentReport,
    QualityFlywheel,
    Session,
    ToolCall,
    conversation_flow_metric,
    tool_selection_and_params_metric,
    traditional_final_text_metric,
)


def _optimize_support_agent(agent: DeployedAgent, report: ExperimentReport) -> None:
    """Fix recurring IssueClusters by updating ADK instructions and tool policy."""
    causes = " ".join(c.root_cause for c in report.issue_clusters)
    if "wrong_tool" in causes:
        agent.instruction += " strict_escalation"
        agent.tool_policies["escalate_ticket"] = {"priority": "high"}
    if "bad_parameter" in causes:
        agent.instruction += " check_quota_first"


def run_demo() -> dict[str, object]:
    """Contrast traditional vs. agent eval, then execute one Quality Flywheel lap."""
    cases = [
        EvalCase(
            case_id="outage_p1",
            prompts=("Production outage P1: dashboard is down",),
            reference_answer="escalated with high priority",
            expected_tools=(ToolCall.from_dict("escalate_ticket", {"priority": "high"}),),
        ),
        EvalCase(
            case_id="quota_check",
            prompts=("Need help checking my Cloud GPU quota limit",),
            reference_answer="quota allocation",
            expected_tools=(ToolCall.from_dict("lookup_quota", {"region": "us-central1"}),),
        ),
        EvalCase(
            case_id="general_docs",
            prompts=("Where do I find IAM best practices?",),
            reference_answer="Cloud documentation",
            expected_tools=(ToolCall.from_dict("search_kb", {"topic": "general"}),),
        ),
    ]

    day_zero_agent = DeployedAgent(
        agent_id="cloud-support-triage-v0",
        instruction="Be polite and concise.",
    )

    # Traditional eval passes everything because replies sound polite
    traditional_suite = EvaluationSuite([traditional_final_text_metric()])
    trad_report = traditional_suite.run_experiment(
        experiment_id="traditional_text_only",
        cases=cases,
        agent=day_zero_agent,
    )

    # Agent evaluation inspects tool selection, parameters, and flow
    agent_suite = EvaluationSuite(
        [
            traditional_final_text_metric(),
            tool_selection_and_params_metric(),
            conversation_flow_metric(),
        ]
    )
    flywheel = QualityFlywheel(agent_suite)
    lap = flywheel.run_lap(
        agent=day_zero_agent,
        cases=cases,
        optimizer=_optimize_support_agent,
    )

    # Scheduled online monitor sample (inject one drifted live session)
    live_good = Session("live_1")
    day_zero_agent.invoke(live_good, cases[0].prompts[0])
    live_drifted = Session("live_2")
    live_drifted.add_trace(
        user_input=cases[2].prompts[0],
        tool_calls=[ToolCall.from_dict("search_kb", {"topic": "general"})],
        model_response=cases[2].reference_answer,
        goal_aligned=False,
    )
    monitor_report = agent_suite.run_online_monitor(
        monitor_id="prod_hourly_sample",
        live_samples=[(cases[0], live_good), (cases[2], live_drifted)],
    )

    return {
        "traditional_pass_rate": trad_report.pass_rate,
        "flywheel_lap_1": {
            "baseline_pass_rate": lap.baseline_pass_rate,
            "post_optimization_pass_rate": lap.post_optimization_pass_rate,
            "quality_delta": lap.quality_delta,
            "baseline_clusters": [c.root_cause for c in lap.baseline_clusters],
            "remaining_clusters": [c.root_cause for c in lap.remaining_clusters],
        },
        "online_monitor": {
            "pass_rate": monitor_report.pass_rate,
            "drift_detected": monitor_report.drift_detected,
            "clusters": [c.root_cause for c in monitor_report.issue_clusters],
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
