"""Unit tests mapped to specs/agent-definition.md."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from agent_registry import AgentPlatform, BaseEnvironment, P4SABucketStore, SourceMount
from cymbal_agent_setup import run_setup_demo

BASE_DIR = Path(__file__).resolve().parent.parent


class DefiningAgentTests(unittest.TestCase):
    """Validates LRO error checking, immutability, lazy provisioning, source types, and P4SA."""

    def setUp(self) -> None:
        self.store = P4SABucketStore("service-123@gcp-sa-aiplatform.iam.gserviceaccount.com")
        self.store.put_object("gs://cymbal-sales", "q3_sales.csv", "UMB-101,-40")
        self.platform = AgentPlatform(bucket_store=self.store)

    def test_scenario_rest_lro_polling_and_error_check(self) -> None:
        op = self.platform.create_rest(
            id="cymbal-merch-analyst",
            base_agent="antigravity-preview-05-2026",
            system_instruction="Analyze sales.",
            polls_required=2,
            inject_error="Quota exceeded during provisioning",
        )
        self.assertFalse(op.done)
        op = self.platform.poll_operation(op.name)
        self.assertFalse(op.done)
        op = self.platform.poll_operation(op.name)
        self.assertTrue(op.done)
        self.assertEqual(op.error, "Quota exceeded during provisioning")
        self.assertIsNone(op.result)

    def test_scenario_immutable_id_and_crud_lifecycle(self) -> None:
        agent = self.platform.create_sdk(
            id="cymbal-merch-analyst",
            base_agent="antigravity-preview-05-2026",
            system_instruction="v1",
        )
        self.assertEqual(len(self.platform.list()), 1)

        updated = self.platform.update(agent.id, system_instruction="v2")
        self.assertEqual(updated.system_instruction, "v2")

        with self.assertRaises(ValueError):
            self.platform.update(agent.id, id="renamed-id")

        self.platform.delete(agent.id)
        self.assertEqual(self.platform.list(), [])

    def test_scenario_remote_sandbox_provisions_lazily(self) -> None:
        agent = self.platform.create_sdk(
            id="cymbal-merch-analyst",
            base_agent="antigravity-preview-05-2026",
            system_instruction="Analyze sales.",
            base_environment={"type": "remote", "sources": [], "network": {"allowlist": [{"domain": "*"}]}},
        )
        self.assertFalse(self.platform.is_sandbox_provisioned(agent.id))

        sandbox = self.platform.start_interaction(agent.id)
        self.assertTrue(self.platform.is_sandbox_provisioned(agent.id))
        self.assertEqual(sandbox.network_allowlist, ("*",))

    def test_scenario_only_gcs_and_skill_sources_valid(self) -> None:
        with self.assertRaises(ValueError):
            SourceMount(type="s3", source="s3://wrong-cloud", target="/.agent/data")

        env = BaseEnvironment(
            sources=(
                SourceMount(type="gcs", source="gs://cymbal-sales", target="/.agent/data"),
                SourceMount(type="skill", source="registry://cymbal/retail", target="/.agent/skills/retail"),
            )
        )
        self.assertEqual(len(env.sources), 2)

    def test_scenario_missing_p4sa_permission_fails_with_not_found_at_runtime(self) -> None:
        agent = self.platform.create_sdk(
            id="cymbal-no-p4sa",
            base_agent="antigravity-preview-05-2026",
            system_instruction="Read sales.",
            base_environment={
                "type": "remote",
                "sources": [{"type": "gcs", "source": "gs://cymbal-sales", "target": "/.agent/data"}],
            },
        )
        sandbox = self.platform.start_interaction(agent.id)
        with self.assertRaises(FileNotFoundError) as ctx:
            sandbox.read_file("/.agent/data/q3_sales.csv")
        self.assertIn("not found", str(ctx.exception))

        self.store.grant_p4sa_read("gs://cymbal-sales")
        self.assertEqual(sandbox.read_file("/.agent/data/q3_sales.csv"), "UMB-101,-40")

    def test_dev_and_prod_configs_and_demo(self) -> None:
        dev_cfg = json.loads((BASE_DIR / "configs" / "cymbal-agent-dev.json").read_text(encoding="utf-8"))
        prod_cfg = json.loads((BASE_DIR / "configs" / "cymbal-agent-prod.json").read_text(encoding="utf-8"))
        self.assertEqual(dev_cfg["base_environment"]["network"]["allowlist"], [{"domain": "*"}])
        self.assertEqual(
            prod_cfg["base_environment"]["network"]["allowlist"],
            [{"domain": "inventory.cymbal.internal"}],
        )

        demo = run_setup_demo()
        self.assertFalse(demo["provisioned_before_first_interaction"])
        self.assertTrue(demo["provisioned_after_first_interaction"])
        self.assertIn("UMB-101,-40", str(demo["mounted_file_preview"]))


if __name__ == "__main__":
    unittest.main()
