"""Unit tests mapped to specs/deploy-to-gemini.md."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from deploy_pipeline import (
    AgentRuntimeDeployer,
    AgentTree,
    GeminiRegistrationService,
    is_region_compatible,
)
from support_deploy_demo import run_deployment_demo

BASE_DIR = Path(__file__).resolve().parent.parent


class DeployToGeminiTests(unittest.TestCase):
    """Validates Agent Runtime packaging, SDK config bounds, region rules, cross-project IAM, and sharing."""

    def setUp(self) -> None:
        self.deployer = AgentRuntimeDeployer()
        self.tree = AgentTree("support_coordinator", ("billing_agent", "shipping_agent", "returns_agent"))

    def test_scenario_multi_agent_tree_deploys_as_single_reasoning_engine(self) -> None:
        engine = self.deployer.create(
            project="cymbal-agents",
            region="us-central1",
            agent_tree=self.tree,
            config={"display_name": "Support Coordinator", "min_instances": 1, "max_instances": 5},
        )
        self.assertRegex(engine.resource_path, r"^projects/cymbal-agents/locations/us-central1/reasoningEngines/\d+$")
        self.assertEqual(
            engine.hosted_agents,
            ("support_coordinator", "billing_agent", "shipping_agent", "returns_agent"),
        )

    def test_scenario_sdk_validates_sources_and_scaling_bounds(self) -> None:
        with self.assertRaises(ValueError):
            self.deployer.create(project="p", region="us-central1", agent_tree=self.tree, source_kind="ftp_drop")

        with self.assertRaises(ValueError):
            self.deployer.create(
                project="p",
                region="us-central1",
                agent_tree=self.tree,
                config={"min_instances": 5, "max_instances": 2},
            )

        for src in ("in_memory", "local_source", "container_image", "git_repo"):
            res = self.deployer.create(project="p", region="us-central1", agent_tree=self.tree, source_kind=src)
            self.assertEqual(res.source_kind, src)

    def test_scenario_gemini_registration_enforces_region_compatibility(self) -> None:
        self.assertTrue(is_region_compatible("us", "us-central1"))
        self.assertFalse(is_region_compatible("us", "europe-west1"))
        self.assertTrue(is_region_compatible("global", "europe-west1"))

        eu_engine = self.deployer.create(project="cymbal-app", region="europe-west1", agent_tree=self.tree)
        gemini = GeminiRegistrationService()
        with self.assertRaises(ValueError):
            gemini.register(
                app_project="cymbal-app",
                app_id="app-us",
                app_location="us",
                display_name="Support",
                description="Handles support.",
                reasoning_engine=eu_engine.resource_path,
            )

        global_reg = gemini.register(
            app_project="cymbal-app",
            app_id="app-global",
            app_location="global",
            display_name="Support",
            description="Handles support.",
            reasoning_engine=eu_engine.resource_path,
        )
        self.assertEqual(global_reg.app_location, "global")

    def test_scenario_cross_project_requires_discovery_engine_service_agent_role(self) -> None:
        engine = self.deployer.create(project="cymbal-agents", region="us-central1", agent_tree=self.tree)
        gemini = GeminiRegistrationService()

        with self.assertRaises(PermissionError):
            gemini.register(
                app_project="cymbal-enterprise-app",
                app_id="app-us",
                app_location="us",
                display_name="Support",
                description="Handles billing and order tracking.",
                reasoning_engine=engine.resource_path,
            )

        gemini.grant_cross_project_role("cymbal-agents")
        reg = gemini.register(
            app_project="cymbal-enterprise-app",
            app_id="app-us",
            app_location="us",
            display_name="Support",
            description="Handles billing and order tracking.",
            reasoning_engine=engine.resource_path,
        )
        self.assertEqual(
            reg.rest_payload["adkAgentDefinition"]["provisionedReasoningEngine"]["reasoningEngine"],
            engine.resource_path,
        )

    def test_scenario_sharing_across_email_wif_and_all_users(self) -> None:
        example_payload = json.loads((BASE_DIR / "configs" / "deploy_payload_example.json").read_text(encoding="utf-8"))
        self.assertIn("adkAgentDefinition", example_payload)

        out = run_deployment_demo()
        principals = out["shared_principals"]
        types = [p["principal_type"] for p in principals]
        self.assertEqual(types, ["group_email", "workforce_identity", "all_users"])


if __name__ == "__main__":
    unittest.main()
