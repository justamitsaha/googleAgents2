"""Offline console walkthrough for gcp_support_agent."""

from __future__ import annotations

import json

from console_workspace_model import (
    AgentDeploymentHub,
    EvaluationControlCenter,
    RecordedSession,
    TraceTurn,
    resolve_console_location,
)


def run_demo() -> dict[str, object]:
    """Walk through Deployment tabs, zero-data readiness, Traces, and Evaluation Page."""
    deployment = AgentDeploymentHub(name="gcp_support_agent")
    eval_page = EvaluationControlCenter()

    # 1. Verify initial Dashboard counts and empty Evaluation tab trends
    initial_dashboard = deployment.dashboard_summary()
    initial_trends_count = len(deployment.evaluation_tab_trends())

    # 2. Record raw sessions (Traces tab + Dashboard counts update)
    deployment.record_session(
        RecordedSession(
            session_id="sess_101",
            turns=(
                TraceTurn(1, "Check Cloud SQL quota", "lookup_quota", "Quota is 80% used."),
                TraceTurn(2, "Request increase to 500GB", "request_quota_increase", "Submitted."),
            ),
        )
    )
    deployment.record_session(
        RecordedSession(
            session_id="sess_102",
            turns=(TraceTurn(1, "Urgent P1 outage", "escalate_ticket", "Escalated to P1."),),
        )
    )

    populated_dashboard = deployment.dashboard_summary()
    inspected = deployment.inspect_trace_session("sess_101")

    # 3. Use separate Evaluation page tabs: Metrics -> Experiments -> Online monitors
    eval_page.create_metric("tool_correctness", "All tool calls must match intent.")
    exp_run = eval_page.start_experiment(
        run_id="exp_day_1",
        metric_names=["tool_correctness"],
        deployment=deployment,
    )
    eval_page.schedule_online_monitor("hourly_prod_check", ["tool_correctness"])
    trend = eval_page.execute_online_monitor("hourly_prod_check", deployment)

    return {
        "routes": {
            "define_metric": resolve_console_location("define_metric"),
            "start_experiment": resolve_console_location("start_experiment"),
            "inspect_conversation_turns": resolve_console_location("inspect_conversation_turns"),
            "read_quality_trends": resolve_console_location("read_quality_trends"),
        },
        "initial_has_eval_data": initial_dashboard["has_eval_data"],
        "initial_trends_count": initial_trends_count,
        "populated_dashboard": populated_dashboard,
        "inspected_session_turns": len(inspected.turns),
        "experiment_pass_rate": exp_run.pass_rate,
        "deployment_trends_after_monitor": [
            {"monitor": t.monitor_name, "pass_rate": t.pass_rate}
            for t in deployment.evaluation_tab_trends()
        ],
        "latest_monitor_sample_size": trend.sample_size,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
