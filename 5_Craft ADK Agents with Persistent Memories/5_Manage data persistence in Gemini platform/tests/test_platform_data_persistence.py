"""Unit tests mapped 1-to-1 to specs/platform-data-persistence.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from platform_persistence import (  # noqa: E402
    ADKAgentApp,
    AgentRuntimeService,
    ContainerSpec,
    MemoryBankService,
    ResourceAllocation,
    SessionsService,
    SkillPackage,
    SkillRegistryService,
)
from runtime_persistence_demo import run_demo  # noqa: E402


class PlatformDataPersistenceTests(unittest.TestCase):
    """Offline tests covering Sessions, Memory Bank, Skill Registry, and Agent Runtime."""

    def test_scenario_sessions_require_user_id_and_preserve_events(self) -> None:
        sessions = SessionsService()
        with self.assertRaises(ValueError):
            sessions.create_session(user_id="")

        sess = sessions.create_session(user_id="user-42", session_id="s1")
        sessions.append_event(sess.session_id, role="user", content="Hello")
        sessions.append_event(sess.session_id, role="tool", content="lookup()", event_type="tool_action")
        sessions.append_event(sess.session_id, role="agent", content="Hi there")

        events = sessions.list_events(sess.session_id)
        self.assertEqual([e.role for e in events], ["user", "tool", "agent"])
        self.assertEqual(events[1].event_type, "tool_action")

    def test_scenario_retrieve_memories_all_vs_similarity(self) -> None:
        mb = MemoryBankService()
        mb.create_memory("user-42", "Billing currency is EUR")
        mb.create_memory("user-42", "My timezone is UTC")
        mb.create_memory("user-42", "Prefer concise bullet responses")

        all_memories = mb.retrieve_memories("user-42", mode="all")
        self.assertEqual(len(all_memories), 3)

        similar = mb.retrieve_memories("user-42", query="What is my billing currency?", mode="similarity")
        self.assertEqual(len(similar), 1)
        self.assertEqual(similar[0].fact, "Billing currency is EUR")

    def test_scenario_generate_memories_vs_explicit_create_memory(self) -> None:
        sessions = SessionsService()
        mb = MemoryBankService()
        sess = sessions.create_session(user_id="user-42", session_id="s-gen")
        sessions.append_event("s-gen", role="user", content="My timezone is UTC. Prefer concise answers.")

        first = mb.generate_memories(sessions, "s-gen")
        second = mb.generate_memories(sessions, "s-gen")
        self.assertEqual(len(first), 2)
        self.assertEqual(second[0].revision, 2)
        self.assertEqual(len(mb.retrieve_memories("user-42", mode="all")), 2)

        explicit = mb.create_memory("user-42", "Escalation channel is #plat-ops", category="explicit_tool")
        self.assertEqual(explicit.category, "explicit_tool")
        self.assertEqual(len(mb.retrieve_memories("user-42", mode="all")), 3)

    def test_scenario_cross_session_adk_continuity_and_direct_api(self) -> None:
        sessions = SessionsService()
        mb = MemoryBankService()
        registry = SkillRegistryService()
        registry.register_skill(
            SkillPackage(
                name="billing-helper",
                description="Handles invoice and currency questions",
                instructions="Use retrieved billing currency memory.",
                code_entry="billing.py",
            )
        )
        runtime = AgentRuntimeService()
        deployed = runtime.deploy_agent(
            project_id="cymbal-prod",
            location="us-central1",
            agent_id="adk-concierge",
            agent=ADKAgentApp(),
            container_spec=ContainerSpec("adk:1.0", ("apt-get install -y jq",)),
            resources=ResourceAllocation(cpu_cores=2, memory_gb=4, persistent_storage_gb=10),
            sessions=sessions,
            memory_bank=mb,
            skill_registry=registry,
        )

        # Session 1 stores preference and generates memory at end of turn
        runtime.query_agent(deployed.resource_name, "user-42", "Billing currency is EUR.", session_id="sess-a")
        # Session 2 auto-retrieves it
        turn2 = runtime.query_agent(
            deployed.resource_name,
            "user-42",
            "Check billing currency for next invoice",
            session_id="sess-b",
        )
        self.assertIn("Billing currency is EUR", turn2["injected_memories"])
        self.assertEqual(turn2["skills_used"], ["billing-helper"])

        # Direct non-ADK API still works directly on SessionsService
        direct = sessions.create_session("user-direct", session_id="direct-1")
        sessions.append_event(direct.session_id, "user", "Direct API call")
        self.assertEqual(len(sessions.list_events("direct-1")), 1)

    def test_scenario_agent_runtime_deploy_query_and_delete_lifecycle(self) -> None:
        runtime = AgentRuntimeService()
        deployed = runtime.deploy_agent(
            project_id="cymbal-prod",
            location="us-central1",
            agent_id="lifecycle-bot",
            agent=ADKAgentApp("lifecycle-bot"),
            container_spec=ContainerSpec("adk:1.0", ("pip install -q httpx",)),
            resources=ResourceAllocation(cpu_cores=4, memory_gb=8, persistent_storage_gb=50),
        )
        self.assertEqual(deployed.status, "ACTIVE")
        self.assertEqual(deployed.resources.persistent_storage_gb, 50)
        self.assertEqual(deployed.container_spec.build_install_script, ("pip install -q httpx",))

        res = runtime.query_agent(deployed.resource_name, "user-7", "Hello runtime")
        self.assertIn("lifecycle-bot", res["reply"])

        runtime.delete_agent(deployed.resource_name)
        self.assertEqual(runtime.list_agents(), [])
        with self.assertRaises(KeyError):
            runtime.query_agent(deployed.resource_name, "user-7", "Hello again")

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["turn1_generated"], ["Billing currency is EUR"])
        self.assertEqual(summary["turn2_explicit"], ["Primary escalation contact is platform-ops@cymbal.example"])
        self.assertIn("Billing currency is EUR", summary["turn3_injected_memories"])
        self.assertEqual(summary["turn3_skills_used"], ["invoice-lookup"])
        self.assertEqual(summary["direct_api_event_count"], 1)
        self.assertEqual(summary["remaining_deployments"], 0)


if __name__ == "__main__":
    unittest.main()
