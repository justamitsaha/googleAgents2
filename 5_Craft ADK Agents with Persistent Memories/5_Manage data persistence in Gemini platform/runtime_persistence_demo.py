"""Offline demonstration of Agent Runtime + Sessions + Memory Bank + Skill Registry."""

from __future__ import annotations

import json
from pathlib import Path

from platform_persistence import (
    ADKAgentApp,
    AgentRuntimeService,
    ContainerSpec,
    MemoryBankService,
    ResourceAllocation,
    SessionsService,
    SkillPackage,
    SkillRegistryService,
)


def run_demo() -> dict[str, object]:
    """Deploy an agent from config, run cross-session memory + direct API flows, and clean up."""
    base_dir = Path(__file__).resolve().parent
    config = json.loads((base_dir / "configs" / "runtime_deployment.json").read_text(encoding="utf-8"))

    sessions = SessionsService()
    memory_bank = MemoryBankService()
    skill_registry = SkillRegistryService()
    skill_registry.register_skill(
        SkillPackage(
            name="invoice-lookup",
            description="Look up invoices, billing currency, and payment status.",
            instructions="Check customer billing currency memory before formatting amounts.",
            code_entry="skills/invoice_lookup.py",
        )
    )

    runtime = AgentRuntimeService()
    deployed = runtime.deploy_agent(
        project_id=config["project_id"],
        location=config["location"],
        agent_id=config["agent_id"],
        agent=ADKAgentApp(name=config["agent_id"]),
        container_spec=ContainerSpec(
            base_image=config["container_spec"]["base_image"],
            build_install_script=tuple(config["container_spec"]["build_install_script"]),
            env=config["container_spec"]["env"],
        ),
        resources=ResourceAllocation(**config["resources"]),
        sessions=sessions,
        memory_bank=memory_bank,
        skill_registry=skill_registry,
    )

    # Session 1 via ADK-managed Agent Runtime (auto-extracts durable preference)
    turn1 = runtime.query_agent(
        deployed.resource_name,
        user_id="user-42",
        prompt="Billing currency is EUR. Show my latest invoice summary.",
        session_id="sess-001",
    )
    # Explicit memory-as-a-tool write (CreateMemory)
    turn2 = runtime.query_agent(
        deployed.resource_name,
        user_id="user-42",
        prompt="Remember: Primary escalation contact is platform-ops@cymbal.example",
        session_id="sess-001",
    )

    # Session 2 starts fresh but inherits long-term memories via RetrieveMemories
    turn3 = runtime.query_agent(
        deployed.resource_name,
        user_id="user-42",
        prompt="Check my billing invoice currency preference.",
        session_id="sess-002",
        retrieval_mode="similarity",
    )

    # Direct Sessions API usage outside ADK
    direct_sess = sessions.create_session(user_id="user-99", session_id="direct-api-01")
    sessions.append_event(direct_sess.session_id, role="user", content="My timezone is UTC")
    direct_events = len(sessions.list_events(direct_sess.session_id))

    runtime.delete_agent(deployed.resource_name)

    return {
        "deployed_resource": deployed.resource_name,
        "turn1_generated": turn1["generated_memories"],
        "turn2_explicit": turn2["explicit_memories_saved"],
        "turn3_injected_memories": turn3["injected_memories"],
        "turn3_skills_used": turn3["skills_used"],
        "direct_api_event_count": direct_events,
        "remaining_deployments": len(runtime.list_agents()),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
