"""Tests mapped to specs/tools-and-skills.md."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from capabilities_registry import (
    RegionalSkillRegistry,
    package_skill_dir,
    run_local_function_turn,
    run_opt_in_search,
    validate_tools_config,
)
from cymbal_capabilities_demo import assemble_cymbal_capabilities

BASE_DIR = Path(__file__).resolve().parent.parent


class ExtendingCapabilitiesTests(unittest.TestCase):
    """Validates Lesson 4 tool rules, annotations, local turn dispatch, and Skill Registry."""

    def test_scenario_durable_mcp_rejects_embedded_tokens(self) -> None:
        with self.assertRaises(ValueError):
            validate_tools_config(
                [
                    {
                        "type": "mcp_server",
                        "name": "inventory",
                        "url": "https://mcp.example/inventory",
                        "token": "leaked-secret",
                    }
                ]
            )

        valid = validate_tools_config(
            [{"type": "mcp_server", "name": "inventory", "url": "https://mcp.example/inventory"}]
        )
        self.assertEqual(len(valid), 1)

    def test_scenario_opt_in_google_search_emits_annotations(self) -> None:
        with self.assertRaises(PermissionError):
            run_opt_in_search("test query", [{"type": "code_execution"}])

        res = run_opt_in_search("umbrella demand", [{"type": "google_search"}])
        self.assertIn("annotations", res)
        self.assertGreaterEqual(len(res["annotations"]), 1)

    def test_scenario_local_function_executes_in_caller_process(self) -> None:
        turn = run_local_function_turn(
            {"name": "lookup_erp", "args": {"sku": "UMB-101"}},
            local_registry={"lookup_erp": lambda sku: {"sku": sku, "supplier": "RainCo"}},
        )
        self.assertEqual(turn["tool_response"]["result"]["supplier"], "RainCo")

    def test_scenario_package_requires_skill_md_and_publishes_via_regional_lro(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                package_skill_dir(Path(tmp))

        with self.assertRaises(ValueError):
            RegionalSkillRegistry(project="p", region="global")

        pkg = package_skill_dir(BASE_DIR / "skills" / "retail-decline-diagnosis")
        registry = RegionalSkillRegistry(project="cymbal-prod", region="us-central1")
        op = registry.create_skill(pkg, polls_required=1)
        self.assertFalse(op.done)
        op = registry.poll_operation(op.operation_id)
        self.assertTrue(op.done)
        self.assertIsNotNone(op.result)
        self.assertEqual(op.result.version, "v1")

        matches = registry.search("retail decline SKUs")
        self.assertEqual(len(matches), 1)

    def test_scenario_prod_pins_skill_version_while_dev_tracks_latest(self) -> None:
        pkg = package_skill_dir(BASE_DIR / "skills" / "retail-decline-diagnosis")
        registry = RegionalSkillRegistry(project="cymbal-prod", region="us-central1")
        v1 = registry.create_skill(pkg, polls_required=0).result
        v2 = registry.create_skill(pkg, polls_required=0).result
        assert v1 is not None and v2 is not None

        prod_mount = registry.resolve_mount(v1.resource_path)
        dev_mount = registry.resolve_mount(
            "projects/cymbal-prod/locations/us-central1/skills/retail-decline-diagnosis"
        )
        self.assertIn("/.agent/skills/retail-decline-diagnosis/SKILL.md", prod_mount)
        self.assertEqual(v1.version, "v1")
        self.assertEqual(v2.version, "v2")
        self.assertIn("/.agent/skills/retail-decline-diagnosis/scripts/rank_declines.py", dev_mount)

    def test_demo_runs_end_to_end(self) -> None:
        out = assemble_cymbal_capabilities()
        self.assertTrue(out["runtime_mcp_token_attached"])
        self.assertGreaterEqual(int(out["search_annotations_count"]), 1)


if __name__ == "__main__":
    unittest.main()
