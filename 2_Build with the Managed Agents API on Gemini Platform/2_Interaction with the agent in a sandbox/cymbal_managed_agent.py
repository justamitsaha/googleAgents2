"""Cymbal Retail example wired onto Control Plane (Agents API) and Data Plane (Interactions API)."""

from __future__ import annotations

import json
from typing import Any

from managed_agents_runtime import (
    AgentDefinition,
    EnvironmentBounds,
    EphemeralSandbox,
    ManagedAgentsClient,
    ToolSpec,
)

SAMPLE_Q3_SALES = json.dumps(
    {
        "region": "Northeast",
        "products": [
            {"sku": "UMB-101", "change_pct": -40.0},
            {"sku": "UMB-102", "change_pct": -35.0},
            {"sku": "UMB-103", "change_pct": -30.0},
            {"sku": "UMB-104", "change_pct": -24.0},
            {"sku": "UMB-105", "change_pct": -20.0},
            {"sku": "UMB-106", "change_pct": -2.0},
        ],
    }
)

SAMPLE_INVENTORY = {
    "UMB-101": {"on_hand": 0, "status": "OUT_OF_STOCK"},
    "UMB-102": {"on_hand": 10, "status": "CRITICAL_LOW"},
    "UMB-103": {"on_hand": 5, "status": "CRITICAL_LOW"},
    "UMB-104": {"on_hand": 4, "status": "CRITICAL_LOW"},
    "UMB-105": {"on_hand": 0, "status": "OUT_OF_STOCK"},
    "UMB-106": {"on_hand": 200, "status": "HEALTHY"},
}


def builtin_read_sales_file(sandbox: EphemeralSandbox, path: str) -> dict[str, Any]:
    """Built-in sandbox filesystem tool."""
    return json.loads(sandbox.read_mounted_file(path))


def mcp_fetch_inventory(skus: list[str]) -> dict[str, dict[str, Any]]:
    """MCP server tool simulating a scoped inventory endpoint call."""
    return {sku: SAMPLE_INVENTORY[sku] for sku in skus if sku in SAMPLE_INVENTORY}


def local_classify_decline(worst_skus: list[str], inventory: dict[str, dict[str, Any]]) -> str:
    """Local Python tool classifying stock vs demand problem."""
    constrained = sum(1 for s in worst_skus if inventory[s]["status"] in {"OUT_OF_STOCK", "CRITICAL_LOW"})
    return "STOCK_PROBLEM" if constrained == len(worst_skus) else "DEMAND_OR_MIXED"


def cymbal_reason_act_planner(
    _agent: AgentDefinition,
    user_input: str,
    _sandbox: EphemeralSandbox,
    trace: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic step planner demonstrating the 3-step reason-act loop over all 3 tool kinds."""
    if "umbrella" not in user_input.lower():
        return {"type": "final", "output": {"summary": f"Handled general query: {user_input}"}}

    step = len(trace)
    if step == 0:
        return {
            "type": "tool_call",
            "tool": "read_mounted_file",
            "args": {"path": "skills/cymbal/q3_sales.json"},
        }
    if step == 1:
        products = trace[0]["observation"]["products"]
        worst_five = [p["sku"] for p in sorted(products, key=lambda x: x["change_pct"])[:5]]
        return {
            "type": "tool_call",
            "tool": "inventory_mcp",
            "args": {"skus": worst_five},
        }
    if step == 2:
        worst_five = trace[1]["args"]["skus"]
        inventory = trace[1]["observation"]
        return {
            "type": "tool_call",
            "tool": "classify_decline",
            "args": {"worst_skus": worst_five, "inventory": inventory},
        }

    return {
        "type": "final",
        "output": {
            "worst_five_skus": trace[1]["args"]["skus"],
            "inventory": trace[1]["observation"],
            "classification": trace[2]["observation"],
        },
    }


def create_cymbal_client() -> ManagedAgentsClient:
    """Instantiate a client, define the agent via LRO on control plane, and return it."""
    client = ManagedAgentsClient(planner_fn=cymbal_reason_act_planner)
    op = client.agents.create(
        id="cymbal-merch-analyst",
        base_agent="gemini-2.5-pro",
        system_instruction="Analyze retail sales declines using mounted data and live inventory.",
        tools=[
            ToolSpec(name="read_mounted_file", kind="built_in", handler=builtin_read_sales_file),
            ToolSpec(name="inventory_mcp", kind="mcp", handler=mcp_fetch_inventory),
            ToolSpec(name="classify_decline", kind="local", handler=local_classify_decline),
        ],
        environment=EnvironmentBounds(
            mounted_files={"skills/cymbal/q3_sales.json": SAMPLE_Q3_SALES},
            network_allowlist=("https://inventory.cymbal.internal/mcp",),
        ),
        polls_until_done=1,
    )
    while not op.done:
        op = client.agents.poll_operation(op.operation_id)
    return client


if __name__ == "__main__":
    client = create_cymbal_client()
    result = client.interactions.create(
        agent="cymbal-merch-analyst",
        input="Umbrella sales dropped 18% last quarter in the Northeast.",
    )
    print(json.dumps({"output": result.output, "tool_kinds_used": [t["kind"] for t in result.trace]}, indent=2))
