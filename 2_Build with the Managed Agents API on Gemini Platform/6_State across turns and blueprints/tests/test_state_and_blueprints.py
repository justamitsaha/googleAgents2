"""Unit tests mapped to specs/state-and-blueprints.md."""

from __future__ import annotations

import unittest

from blueprints_demo import cymbal_multi_turn_stepper
from state_and_blueprints import AgentBlueprintFactory, StatefulDataPlane


class StateAndBlueprintsTests(unittest.TestCase):
    """Verifies multi-turn env/conversation reuse, nested scopes, and blueprint derivation."""

    def setUp(self) -> None:
        self.plane = StatefulDataPlane(step_fn=cymbal_multi_turn_stepper)

    def test_scenario_reusing_prev_id_and_env_id_preserves_dialogue_and_files(self) -> None:
        turn1 = self.plane.create(agent="cymbal-composite", input="Analyze Q3 umbrellas")
        self.assertEqual(self.plane.provision_count, 1)

        turn2 = self.plane.create(
            agent="cymbal-composite",
            input="Draft followup reorder memo",
            previous_interaction_id=turn1.id,
            environment=turn1.environment,
        )
        self.assertEqual(self.plane.provision_count, 1)
        self.assertEqual(turn2.environment, turn1.environment)
        self.assertIn("UMB-101", turn2.answer)
        self.assertEqual(len(turn2.dialogue_history), 4)

    def test_scenario_omitting_environment_discards_turn1_files_and_reprovisions(self) -> None:
        turn1 = self.plane.create(agent="cymbal-composite", input="Analyze Q3 umbrellas")
        turn2_fresh = self.plane.create(
            agent="cymbal-composite",
            input="Draft followup reorder memo",
            previous_interaction_id=turn1.id,
            environment=None,
        )
        self.assertEqual(self.plane.provision_count, 2)
        self.assertNotEqual(turn2_fresh.environment, turn1.environment)
        self.assertIn("No sandbox file found", turn2_fresh.answer)
        self.assertEqual(len(turn2_fresh.dialogue_history), 4)

    def test_scenario_iteration_transient_state_resets_while_files_persist(self) -> None:
        turn1 = self.plane.create(agent="cymbal-composite", input="Analyze Q3 umbrellas")
        self.assertEqual(len(turn1.iteration_traces), 2)
        self.assertFalse(turn1.iteration_traces[0]["had_prior_scratch"])
        self.assertFalse(turn1.iteration_traces[1]["had_prior_scratch"])
        self.assertEqual(turn1.iteration_traces[1]["note"], "Read top5_declines.json in iteration 2")

    def test_scenario_one_base_derives_five_blueprints(self) -> None:
        factory = AgentBlueprintFactory()
        variants = ("data_grounded", "single_skill", "mcp_integrated", "skill_library", "composite")
        blueprints = {name: factory.build(name) for name in variants}

        for bp in blueprints.values():
            self.assertEqual(bp.base_agent, factory.base_agent)
            self.assertEqual(bp.description, factory.description)
            self.assertEqual(bp.system_instruction, factory.system_instruction)

        self.assertEqual(len(blueprints["data_grounded"].sources), 1)
        self.assertEqual(len(blueprints["mcp_integrated"].sources), 0)
        self.assertTrue(any(t["type"] == "mcp_server" for t in blueprints["mcp_integrated"].tools))
        self.assertEqual(len(blueprints["skill_library"].sources), 3)
        self.assertEqual(len(blueprints["composite"].sources), 4)
        self.assertEqual(len(blueprints["composite"].tools), 3)


if __name__ == "__main__":
    unittest.main()
