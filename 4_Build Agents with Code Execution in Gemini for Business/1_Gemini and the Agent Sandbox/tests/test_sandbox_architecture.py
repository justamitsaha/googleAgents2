"""Unit tests mapped to specs/sandbox-trust-boundary.md."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from portfolio_sandbox_demo import SAMPLE_PORTFOLIO_CSV, SAFE_GENERATED_CODE, run_portfolio_demo
from sandbox_architecture import AgentEngine, SandboxSecurityError, TrustedAgentRuntime


class SandboxTrustBoundaryTests(unittest.TestCase):
    """Validates AgentEngine ownership, 14-day TTL, isolation guarantees, and sandbox modes."""

    def setUp(self) -> None:
        self.engine = AgentEngine("eng-1")
        self.runtime = TrustedAgentRuntime(
            engine=self.engine,
            runtime_secrets={"API_KEY": "secret-123"},
        )

    def test_scenario_agent_engine_owns_sandboxes_and_enforces_14_day_ttl(self) -> None:
        t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        sbx = self.engine.provision_sandbox(mode="code_execution", owner_id="u1", now=t0)
        self.assertEqual(sbx.engine_id, "eng-1")

        self.assertEqual(self.engine.cleanup_expired(t0 + timedelta(days=13)), [])
        expired = self.engine.cleanup_expired(t0 + timedelta(days=15))
        self.assertEqual(expired, [sbx.sandbox_id])
        with self.assertRaises(KeyError):
            self.engine.get_sandbox(sbx.sandbox_id)

    def test_scenario_code_execution_runs_csv_analysis_with_preinstalled_libs(self) -> None:
        out = self.runtime.run_generated_analysis(
            session_id="s1",
            owner_id="u1",
            input_files={"portfolio.csv": SAMPLE_PORTFOLIO_CSV},
            generated_code=SAFE_GENERATED_CODE,
        )
        self.assertTrue(out["ok"])
        self.assertEqual(out["result"]["total_value_usd"], 7427.0)

    def test_scenario_sandbox_blocks_env_network_and_package_installs(self) -> None:
        for bad_code in (
            "import os\nx = os.environ",
            "import socket\ns = socket.socket()",
            "import urllib.request\nurllib.request.urlopen('http://internal')",
            "pip install requests",
        ):
            with self.subTest(code=bad_code):
                with self.assertRaises(SandboxSecurityError):
                    self.runtime.run_generated_analysis(
                        session_id="s1",
                        owner_id="u1",
                        input_files={},
                        generated_code=bad_code,
                    )

    def test_scenario_concurrent_sandboxes_are_isolated_from_each_other(self) -> None:
        sbx_a = self.engine.provision_sandbox(mode="code_execution", owner_id="analyst-a")
        sbx_b = self.engine.provision_sandbox(mode="code_execution", owner_id="analyst-b")

        sbx_a.write_file("portfolio_a.csv", "secret-a")
        self.assertEqual(sbx_b.list_files(), [])
        with self.assertRaises(FileNotFoundError):
            sbx_b.read_file("portfolio_a.csv")

    def test_scenario_supports_code_execution_and_computer_use_modes_only(self) -> None:
        ce = self.engine.provision_sandbox(mode="code_execution")
        cu = self.engine.provision_sandbox(mode="computer_use")
        self.assertEqual(ce.mode, "code_execution")
        self.assertEqual(cu.mode, "computer_use")

        with self.assertRaises(ValueError):
            self.engine.provision_sandbox(mode="root_shell")  # type: ignore[arg-type]

    def test_demo_runs_cleanly(self) -> None:
        out = run_portfolio_demo()
        self.assertEqual(out["clean_analysis_result"]["total_value_usd"], 7427.0)
        self.assertIn("blocked", str(out["adversarial_blocked_message"]).lower())
        self.assertTrue(out["runtime_secrets_intact"])


if __name__ == "__main__":
    unittest.main()
