"""Unit tests mapped to specs/production-hardening.md."""

from __future__ import annotations

import unittest

from cymbal_hardening_demo import run_hardening_demo
from hardening_and_ops import (
    MAX_AGENT_ID_LENGTH,
    MAX_LIST_PAGE_SIZE,
    ContainmentError,
    HardenedAgentService,
    InvalidArgumentError,
    OperationFailedError,
    OperationHandle,
    SourceScopedReader,
    build_audit_record,
)


class ProductionHardeningTests(unittest.TestCase):
    """Validates containment, REST PATCH rules, platform limits, and defensive ops."""

    def test_scenario_per_source_tokens_contain_reads_to_mounted_bucket(self) -> None:
        reader = SourceScopedReader(
            mounted_sources=[{"type": "gcs", "source": "gs://cymbal-sales", "target": "/.agent/data"}],
            backing_data={
                "gs://cymbal-sales": {"q3.csv": "UMB-101,-40"},
                "gs://cymbal-hr": {"salaries.csv": "secret"},
            },
        )
        content, token = reader.read("gs://cymbal-sales", "q3.csv")
        self.assertEqual(content, "UMB-101,-40")
        self.assertEqual(token, "downscoped-token:gs://cymbal-sales")

        with self.assertRaises(ContainmentError):
            reader.read("gs://cymbal-hr", "salaries.csv")

    def test_scenario_rest_patch_must_resend_sources(self) -> None:
        svc = HardenedAgentService(allow_specific_domains=True)
        sources = [{"type": "gcs", "source": "gs://cymbal-sales", "target": "/.agent/data"}]
        svc.create_agent(
            "cymbal-merch-analyst",
            {"type": "remote", "sources": sources, "network": {"allowlist": [{"domain": "*"}]}},
        ).result()

        wiped = svc.patch_base_environment(
            "cymbal-merch-analyst",
            "base_environment",
            {"base_environment": {"type": "remote", "network": {"allowlist": [{"domain": "*.cymbal.example"}]}}},
        )
        self.assertEqual(wiped.base_environment.get("sources", []), [])

        preserved = svc.patch_base_environment(
            "cymbal-merch-analyst",
            "base_environment",
            {
                "base_environment": {
                    "type": "remote",
                    "sources": sources,
                    "network": {"allowlist": [{"domain": "*.cymbal.example"}]},
                }
            },
        )
        self.assertEqual(preserved.base_environment["sources"], sources)

    def test_scenario_current_release_rejects_specific_domain_with_invalid_argument(self) -> None:
        svc = HardenedAgentService(allow_specific_domains=False)
        svc.create_agent(
            "cymbal-merch-analyst",
            {"type": "remote", "sources": [], "network": {"allowlist": [{"domain": "*"}]}},
        ).result()

        with self.assertRaises(InvalidArgumentError) as ctx:
            svc.patch_base_environment(
                "cymbal-merch-analyst",
                "base_environment",
                {
                    "base_environment": {
                        "type": "remote",
                        "sources": [],
                        "network": {"allowlist": [{"domain": "*.cymbal.example"}]},
                    }
                },
            )
        self.assertIn("INVALID_ARGUMENT", str(ctx.exception))

    def test_scenario_platform_limits_enforce_id_length_and_page_size(self) -> None:
        svc = HardenedAgentService()
        too_long = "a" * (MAX_AGENT_ID_LENGTH + 1)
        with self.assertRaises(InvalidArgumentError):
            svc.create_agent(too_long, {"type": "remote", "sources": [], "network": {"allowlist": [{"domain": "*"}]}})

        svc.create_agent("agent-1", {"type": "remote", "sources": [], "network": {"allowlist": [{"domain": "*"}]}})
        svc.create_agent("agent-2", {"type": "remote", "sources": [], "network": {"allowlist": [{"domain": "*"}]}})

        with self.assertRaises(InvalidArgumentError):
            svc.list_agents(page_size=MAX_LIST_PAGE_SIZE + 1)

        page1 = svc.list_agents(page_size=1)
        self.assertEqual(len(page1["agents"]), 1)
        self.assertEqual(page1["next_page_token"], "1")
        page2 = svc.list_agents(page_size=1, page_token=page1["next_page_token"])
        self.assertEqual(page2["agents"][0].id, "agent-2")
        self.assertIsNone(page2["next_page_token"])

    def test_scenario_defensive_result_accessor_and_audit_record(self) -> None:
        failed_op = OperationHandle(name="operations/fail-1", done=True, _error="Permission denied")
        with self.assertRaises(OperationFailedError):
            failed_op.result()

        audit = build_audit_record(
            run_id="run-1",
            steps=[
                {"type": "function_result", "tool": "inventory_mcp", "observation": "UMB-101: 0"},
                {"type": "model_output", "text": "Stockout root cause"},
            ],
            usage={"input_tokens": 500, "output_tokens": 50, "thought_tokens": 200},
            latency_ms=1200,
        )
        self.assertEqual(audit.usage["thought_tokens"], 200)
        self.assertEqual(len(audit.tool_observations), 1)
        self.assertEqual(audit.final_answer, "Stockout root cause")

    def test_hardening_demo_runs(self) -> None:
        out = run_hardening_demo()
        self.assertIn("INVALID_ARGUMENT", str(out["current_release_error"]))
        self.assertEqual(out["preserved_sources_count"], 1)


if __name__ == "__main__":
    unittest.main()
