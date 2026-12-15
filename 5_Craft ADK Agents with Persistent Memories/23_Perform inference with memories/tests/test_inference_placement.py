"""Unit tests mapped 1-to-1 to specs/inference-memory-placement.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from inference_placement import (  # noqa: E402
    HybridContextAssembler,
    LoadMemoryTool,
    MemoryEntry,
    ProceduralAdaptableAgent,
    inject_memories_into_history,
    render_system_memories_block,
)
from inference_placement_demo import run_demo  # noqa: E402


class InferencePlacementTests(unittest.TestCase):
    """Offline tests covering system instructions, history injection, hybrid, and procedural adaptation."""

    def test_scenario_system_instruction_rendering_and_multimodal_guard(self) -> None:
        rendered, warnings = render_system_memories_block(
            "You are helpful.",
            [MemoryEntry(fact="Senior Python developer", stability="stable", always_include=True)],
        )
        self.assertEqual(warnings, [])
        self.assertIn("<MEMORIES>", rendered)
        self.assertIn("* Senior Python developer", rendered)

        with self.assertRaises(ValueError):
            render_system_memories_block(
                "You are helpful.",
                [
                    MemoryEntry(
                        fact="Dog photo",
                        media_part={"inline_data": {"mime_type": "image/jpeg", "data": b"123"}},
                    )
                ],
            )

    def test_scenario_over_influence_suppression_on_unrelated_query(self) -> None:
        sys_prompt, warnings = render_system_memories_block(
            "SQL helper.",
            [MemoryEntry(fact="User loves marathon running", stability="stable", always_include=False)],
            user_query="Fix SQL JOIN syntax",
            suppress_unrelated_overinfluence=True,
        )
        self.assertNotIn("marathon", sys_prompt.lower())
        self.assertEqual(len(warnings), 1)
        self.assertIn("over-influence", warnings[0].lower())

    def test_scenario_dialogue_history_injection_and_perspective_check(self) -> None:
        contents, warnings = inject_memories_into_history(
            [{"role": "user", "parts": [{"text": "Earlier turn"}]}],
            {"role": "user", "parts": [{"text": "New turn"}]},
            [MemoryEntry(fact="The user likes oat lattes", stability="transient", perspective="third_person")],
            position="before_latest_turn",
        )
        self.assertEqual(len(contents), 3)
        self.assertEqual(contents[1]["source"], "memory_injection")
        self.assertIn("not spoken dialogue", contents[1]["parts"][0]["text"])
        self.assertEqual(len(warnings), 1)
        self.assertIn("Perspective mismatch", warnings[0])

    def test_scenario_hybrid_placement_and_reactive_tool_post_lock(self) -> None:
        assembler = HybridContextAssembler()
        media_mem = MemoryEntry(
            fact="Logo asset",
            stability="stable",
            media_part={"file_data": {"file_uri": "gs://b/logo.png", "mime_type": "image/png"}},
        )
        prompt = assembler.assemble(
            base_system_instruction="Design helper.",
            memories=[
                MemoryEntry(fact="Prefers minimalist UI.", stability="stable", always_include=True),
                media_mem,
            ],
            dialogue_history=[],
            latest_user_prompt="Review logo colors",
        )
        self.assertIn("Prefers minimalist UI.", prompt.system_instruction)
        self.assertNotIn("logo.png", prompt.system_instruction)
        # Media routes cleanly into history
        self.assertTrue(any("file_data" in p for turn in prompt.contents for p in turn["parts"]))

        sys_snapshot = prompt.system_instruction
        tool = LoadMemoryTool([MemoryEntry(fact="Brand primary hex is #0B57D0.")])
        loaded = tool("brand hex", prompt)
        self.assertEqual(loaded, ["Brand primary hex is #0B57D0."])
        self.assertEqual(prompt.system_instruction, sys_snapshot)  # Locked before tool ran
        self.assertEqual(prompt.contents[-1]["source"], "load_memory_tool")

    def test_scenario_procedural_memory_online_adaptation_vs_finetuning(self) -> None:
        agent = ProceduralAdaptableAgent()
        t1 = agent.infer("Return status")
        self.assertFalse(t1["is_json_compliant"])

        agent.learn_playbook("Always emit valid JSON responses.")
        t2 = agent.infer("Return status")
        self.assertTrue(t2["is_json_compliant"])
        self.assertEqual(t1["model_weights_version"], t2["model_weights_version"])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertTrue(summary["multimodal_blocked_in_system"])
        self.assertTrue(summary["system_instruction_has_python"])
        self.assertTrue(summary["marathon_suppressed_overinfluence"])
        self.assertFalse(summary["before_procedural_json"])
        self.assertTrue(summary["after_procedural_json"])
        self.assertTrue(summary["weights_unchanged"])


if __name__ == "__main__":
    unittest.main()
