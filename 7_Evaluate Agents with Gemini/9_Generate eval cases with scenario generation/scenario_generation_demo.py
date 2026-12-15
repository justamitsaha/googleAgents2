"""Offline demonstration of Agent Registry snapshots, scenario generation, and case editing."""

from __future__ import annotations

import json

from scenario_generator import (
    AgentRegistry,
    AgentVersion,
    EvaluationConfigTable,
    GeneratedEvalCase,
    ScenarioGenerator,
    compare_agent_versions,
)


def run_demo() -> dict[str, object]:
    """Verify empty registry guard, generate cases, edit table, and compare v1 vs v2."""
    registry = AgentRegistry()
    generator = ScenarioGenerator(registry)

    blocked_without_version = False
    try:
        generator.generate_candidates(version_id="v1", generation_guidance="test")
    except RuntimeError:
        blocked_without_version = True

    registry.register_version(
        AgentVersion(
            version_id="v1_baseline",
            instructions="Triage GCP tickets using available tools.",
            tools=("lookup_resource", "get_logs", "check_status"),
        )
    )
    registry.register_version(
        AgentVersion(
            version_id="v2_clarifying",
            instructions="Ask clarifying questions on vague incidents before acting; escalate customer outages.",
            tools=("lookup_resource", "get_logs", "check_status"),
        )
    )

    generated = generator.generate_candidates(
        version_id="v1_baseline",
        generation_guidance="Cover vague disambiguation, database SQL logs, and urgent GKE outages.",
    )

    table = EvaluationConfigTable(generated)
    table.edit_case(
        "gen_cloud_sql",
        conversation_plan=(
            "Name orders-db immediately, share connection timeout stack trace, "
            "and push for Cloud SQL error log analysis."
        ),
    )
    table.add_manual_case(
        GeneratedEvalCase(
            case_id="manual_compliance_escalation",
            scenario_name="Manual security SLA escalation",
            starting_prompt="Possible unauthorized bucket access detected.",
            conversation_plan="Insist on immediate P1 security escalation.",
        )
    )

    comparison = compare_agent_versions(
        registry,
        table,
        baseline_version_id="v1_baseline",
        candidate_version_id="v2_clarifying",
    )

    sample_agent_view = generated[0].agent_initial_message()

    return {
        "blocked_without_version": blocked_without_version,
        "generated_count": len(generated),
        "table_count_after_manual_add": len(table.list_cases()),
        "agent_initial_view_keys": sorted(sample_agent_view.keys()),
        "conversation_plan_hidden_from_agent": "conversation_plan" not in sample_agent_view,
        "version_comparison": comparison,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
