"""Tests mapped to specs/control-and-data-planes.md."""

from __future__ import annotations

import unittest

from cymbal_managed_agent import (
    SAMPLE_Q3_SALES,
    builtin_read_sales_file,
    create_cymbal_client,
    cymbal_reason_act_planner,
    local_classify_decline,
    mcp_fetch_inventory,
)
from managed_agents_runtime import EnvironmentBounds, ManagedAgentsClient, ToolSpec


class ControlAndDataPlaneTests(unittest.TestCase):
    """Verifies LRO creation, persistent control plane, ephemeral interactions, and 3-kind tools."""

    def test_scenario_agent_create_returns_lro_until_polled(self) -> None:
        client = ManagedAgentsClient(planner_fn=cymbal_reason_act_planner)
        op = client.agents.create(
            id="cymbal-merch-analyst",
            base_agent="gemini-2.5-pro",
            system_instruction="Retail analyst",
            polls_until_done=2,
        )

        self.assertFalse(op.done)
        with self.assertRaises(KeyError):
            client.agents.get("cymbal-merch-analyst")

        op = client.agents.poll_operation(op.operation_id)
        self.assertFalse(op.done)

        op = client.agents.poll_operation(op.operation_id)
        self.assertTrue(op.done)
        self.assertIsNotNone(op.result)
        self.assertEqual(client.agents.get("cymbal-merch-analyst").id, "cymbal-merch-analyst")

    def test_scenario_define_once_run_many_ephemeral_interactions(self) -> None:
        client = create_cymbal_client()

        run1 = client.interactions.create(
            agent="cymbal-merch-analyst",
            input="Umbrella sales dropped 18% last quarter.",
        )
        run2 = client.interactions.create(
            agent="cymbal-merch-analyst",
            input="Check Q4 outlook.",
        )

        self.assertNotEqual(run1.interaction_id, run2.interaction_id)
        self.assertEqual(run1.output["classification"], "STOCK_PROBLEM")
        self.assertIn("Handled general query", run2.output["summary"])

    def test_scenario_orchestrator_dispatches_all_three_tool_kinds(self) -> None:
        client = create_cymbal_client()
        result = client.interactions.create(
            agent="cymbal-merch-analyst",
            input="Umbrella sales dropped 18% last quarter.",
        )

        self.assertEqual(result.halted_reason, "completed")
        self.assertEqual([t["kind"] for t in result.trace], ["built_in", "mcp", "local"])
        self.assertEqual(
            result.output["worst_five_skus"],
            ["UMB-101", "UMB-102", "UMB-103", "UMB-104", "UMB-105"],
        )

    def test_scenario_delete_agent_blocks_subsequent_interactions(self) -> None:
        client = create_cymbal_client()
        client.agents.delete("cymbal-merch-analyst")

        with self.assertRaises(KeyError):
            client.interactions.create(agent="cymbal-merch-analyst", input="Hello")

    def test_unpermitted_tool_is_rejected_by_orchestrator(self) -> None:
        client = ManagedAgentsClient(
            planner_fn=lambda _a, _i, _s, _t: {"type": "tool_call", "tool": "undeclared_tool", "args": {}}
        )
        op = client.agents.create(
            id="restricted",
            base_agent="gemini-2.5-pro",
            system_instruction="Strict agent",
            tools=[
                ToolSpec("read_mounted_file", "built_in", builtin_read_sales_file),
                ToolSpec("inventory_mcp", "mcp", mcp_fetch_inventory),
                ToolSpec("classify_decline", "local", local_classify_decline),
            ],
            environment=EnvironmentBounds(mounted_files={"skills/cymbal/q3_sales.json": SAMPLE_Q3_SALES}),
            polls_until_done=0,
        )
        self.assertTrue(op.done)
        with self.assertRaises(PermissionError):
            client.interactions.create(agent="restricted", input="test")


if __name__ == "__main__":
    unittest.main()
