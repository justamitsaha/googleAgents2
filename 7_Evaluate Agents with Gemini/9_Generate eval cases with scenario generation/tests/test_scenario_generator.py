"""Unit tests mapped 1-to-1 to specs/scenario_generation.md scenarios."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import unittest

from scenario_generation_demo import run_demo
from scenario_generator import (
    AgentRegistry,
    AgentVersion,
    EvaluationConfigTable,
    GeneratedEvalCase,
    ScenarioGenerator,
    compare_agent_versions,
)


class TestScenarioGenerator(unittest.TestCase):
    """Offline verification of AgentRegistry snapshots, ScenarioGenerator, and table editing."""

    def test_scenario_1_simulation_requires_registered_agent_version(self) -> None:
        """ScenarioGenerator raises RuntimeError when AgentRegistry is empty."""
        registry = AgentRegistry()
        generator = ScenarioGenerator(registry)

        with self.assertRaises(RuntimeError):
            generator.generate_candidates(
                version_id="v1", generation_guidance="vague disambiguation"
            )

        v1 = AgentVersion(version_id="v1", instructions="Help users", tools=("lookup_resource",))
        registry.register_version(v1)
        with self.assertRaises(FrozenInstanceError):
            v1.instructions = "mutated"  # type: ignore[misc]

    def test_scenario_2_generator_builds_cases_from_tools_and_guidance(self) -> None:
        """Synthesizes vague instance, Cloud SQL, and GKE outage cases from AgentVersion."""
        registry = AgentRegistry()
        registry.register_version(
            AgentVersion(
                version_id="v1",
                instructions="Support triage",
                tools=("lookup_resource", "get_logs", "check_status"),
            )
        )
        generator = ScenarioGenerator(registry)
        cases = generator.generate_candidates(
            version_id="v1",
            generation_guidance="vague disambiguation, database SQL logs, and GKE outage escalation",
        )

        self.assertEqual(len(cases), 3)
        self.assertEqual([c.case_id for c in cases], ["gen_vague_instance", "gen_cloud_sql", "gen_gke_outage"])
        self.assertIn("invoke_check_status", cases[2].agent_data)

    def test_scenario_3_case_hides_conversation_plan_from_agent_view(self) -> None:
        """Agent sees only visible starting_prompt while simulator gets hidden plan."""
        case = GeneratedEvalCase(
            case_id="c1",
            scenario_name="Vague test",
            starting_prompt="My instance is down.",
            conversation_plan="Reveal it is a VM only after asked.",
        )
        agent_view = case.agent_initial_message()
        sim_view = case.simulator_script()

        self.assertEqual(agent_view["user_message"], "My instance is down.")
        self.assertNotIn("conversation_plan", agent_view)
        self.assertEqual(sim_view["conversation_plan"], "Reveal it is a VM only after asked.")

    def test_scenario_4_configuration_table_edits_and_manual_additions(self) -> None:
        """EvaluationConfigTable supports editing existing rows and adding custom cases."""
        table = EvaluationConfigTable(
            [
                GeneratedEvalCase(
                    case_id="c1",
                    scenario_name="Initial",
                    starting_prompt="Old prompt",
                    conversation_plan="Old plan",
                )
            ]
        )
        edited = table.edit_case("c1", conversation_plan="Sharpened follow-up plan")
        table.add_manual_case(
            GeneratedEvalCase(
                case_id="c_manual",
                scenario_name="Manual check",
                starting_prompt="Custom prompt",
                conversation_plan="Custom plan",
            )
        )

        rows = {c.case_id: c for c in table.list_cases()}
        self.assertEqual(len(rows), 2)
        self.assertEqual(edited.starting_prompt, "Old prompt")
        self.assertEqual(rows["c1"].conversation_plan, "Sharpened follow-up plan")
        self.assertIn("c_manual", rows)

    def test_scenario_5_registered_versions_v1_v2_compare_on_identical_cases(self) -> None:
        """v1 and v2 snapshots evaluate reproducibly against identical table cases."""
        registry = AgentRegistry()
        registry.register_version(
            AgentVersion(
                version_id="v1",
                instructions="Jump straight to VM troubleshooting.",
                tools=("lookup_resource", "get_logs", "check_status"),
            )
        )
        registry.register_version(
            AgentVersion(
                version_id="v2",
                instructions="Ask clarifying questions before acting on ambiguous incidents.",
                tools=("lookup_resource", "get_logs", "check_status"),
            )
        )

        generator = ScenarioGenerator(registry)
        cases = generator.generate_candidates(
            version_id="v1",
            generation_guidance="vague disambiguation, Cloud SQL, GKE outage",
        )
        table = EvaluationConfigTable(cases)
        diff = compare_agent_versions(
            registry,
            table,
            baseline_version_id="v1",
            candidate_version_id="v2",
        )
        self.assertEqual(diff["case_count"], 3)
        self.assertGreater(diff["v2"], diff["v1"])
        self.assertGreater(diff["delta"], 0.0)

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end scenario generation demo completes cleanly offline."""
        out = run_demo()
        self.assertTrue(out["blocked_without_version"])
        self.assertEqual(out["generated_count"], 3)
        self.assertEqual(out["table_count_after_manual_add"], 4)
        self.assertTrue(out["conversation_plan_hidden_from_agent"])
        self.assertEqual(out["version_comparison"]["v2_clarifying"], 1.0)


if __name__ == "__main__":
    unittest.main()
