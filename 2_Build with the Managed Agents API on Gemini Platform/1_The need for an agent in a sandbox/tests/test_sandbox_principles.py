"""Tests mapped to the 6 Gherkin scenarios in specs/cymbal-sandbox-agent.md."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cymbal_analyzer import (
    DEFAULT_POLICY_PATH,
    INVENTORY_MCP_URL,
    SALES_BUCKET,
    SALES_OBJECT,
    classify_decline_root_cause,
    run_cymbal_umbrella_diagnosis,
)
from sandbox_boundary import (
    EgressGuard,
    MountScopeGuard,
    SandboxPolicy,
    SandboxPool,
    SecurityBoundaryError,
    authorize_iam,
)

BASE_DIR = Path(__file__).resolve().parent.parent


class SandboxPrinciplesTests(unittest.TestCase):
    """Validates Managed Sandbox security boundaries, lifecycle rules, and Cymbal hero task."""

    def setUp(self) -> None:
        self.policy = SandboxPolicy.from_file(DEFAULT_POLICY_PATH)
        self.egress = EgressGuard(self.policy, secret_resolver=lambda ref: "scoped-secret-123")
        self.mounts = MountScopeGuard(self.policy)
        self.pool = SandboxPool(self.policy)

    def test_scenario_zero_ambient_creds_and_default_deny_egress(self) -> None:
        env = self.pool.get_or_create("env-security")
        self.assertEqual(env.ambient_env, {})

        called_urls: list[str] = []
        with self.assertRaises(SecurityBoundaryError):
            self.egress.request(
                "https://evil.example.com/exfiltrate",
                transport=lambda url, _hdrs: called_urls.append(url),
            )
        self.assertEqual(called_urls, [])

    def test_scenario_mcp_token_scoped_to_matching_endpoint_only(self) -> None:
        captured_headers: list[dict[str, str]] = []

        def fake_transport(_url: str, headers: dict[str, str]) -> dict:
            captured_headers.append(headers)
            return {"ok": True}

        res = self.egress.request(INVENTORY_MCP_URL, transport=fake_transport)
        self.assertTrue(res["ok"])
        self.assertEqual(captured_headers[0], {"Authorization": "Bearer scoped-secret-123"})

    def test_scenario_downscoped_gcs_mount_restricts_prefixes(self) -> None:
        sales_text = (BASE_DIR / "data" / "q3_umbrella_sales.json").read_text(encoding="utf-8")
        content = self.mounts.read(SALES_BUCKET, SALES_OBJECT, reader=lambda _b, _p: sales_text)
        self.assertIn("UMB-101", content)

        with self.assertRaises(SecurityBoundaryError):
            self.mounts.read(SALES_BUCKET, "finance/payroll.csv", reader=lambda _b, _p: "secret")

        with self.assertRaises(SecurityBoundaryError):
            self.mounts.read("unmounted-bucket", "any/file.json", reader=lambda _b, _p: "secret")

    def test_scenario_iam_separates_user_and_admin_roles(self) -> None:
        authorize_iam(self.policy, "roles/aiplatform.user", "interact")
        authorize_iam(self.policy, "roles/aiplatform.admin", "create")
        authorize_iam(self.policy, "roles/aiplatform.admin", "delete")

        with self.assertRaises(SecurityBoundaryError):
            authorize_iam(self.policy, "roles/aiplatform.user", "create")

        with self.assertRaises(SecurityBoundaryError):
            authorize_iam(self.policy, "roles/aiplatform.user", "delete")

    def test_scenario_shared_env_id_and_seven_day_ttl_reset(self) -> None:
        t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        t1 = t0 + timedelta(days=3)

        agent_a_env = self.pool.get_or_create("cymbal-q3-env", now=t0)
        agent_a_env.write_file("notes/step1.txt", "Q3 top declines ready", now=t0)
        self.assertEqual(agent_a_env.expires_at, t0 + timedelta(days=7))

        agent_b_env = self.pool.get_or_create("cymbal-q3-env", now=t1)
        self.assertIs(agent_a_env, agent_b_env)
        self.assertEqual(agent_b_env.read_file("notes/step1.txt", now=t1), "Q3 top declines ready")
        self.assertEqual(agent_b_env.expires_at, t1 + timedelta(days=7))

    def test_scenario_cymbal_retail_hero_task_diagnosis(self) -> None:
        env = self.pool.get_or_create("cymbal-hero")
        sales_text = (BASE_DIR / "data" / "q3_umbrella_sales.json").read_text(encoding="utf-8")
        inv_data = json.loads((BASE_DIR / "data" / "live_inventory.json").read_text(encoding="utf-8"))

        diagnosis = run_cymbal_umbrella_diagnosis(
            env=env,
            caller_role="roles/aiplatform.user",
            egress=self.egress,
            mounts=self.mounts,
            gcs_reader=lambda _b, _p: sales_text,
            mcp_transport=lambda _u, _h: inv_data,
        )

        skus = [item["sku"] for item in diagnosis["worst_five_products"]]
        self.assertEqual(skus, ["UMB-101", "UMB-102", "UMB-103", "UMB-104", "UMB-105"])
        self.assertEqual(diagnosis["classification"], "STOCK_PROBLEM")
        self.assertIn("output/diagnosis.json", env.files)

    def test_demand_problem_classification_when_stock_is_healthy(self) -> None:
        worst = [{"sku": "UMB-106"}, {"sku": "UMB-107"}]
        healthy_inv = {
            "UMB-106": {"stock_status": "HEALTHY"},
            "UMB-107": {"stock_status": "HEALTHY"},
        }
        self.assertEqual(classify_decline_root_cause(worst, healthy_inv), "DEMAND_PROBLEM")


if __name__ == "__main__":
    unittest.main()
