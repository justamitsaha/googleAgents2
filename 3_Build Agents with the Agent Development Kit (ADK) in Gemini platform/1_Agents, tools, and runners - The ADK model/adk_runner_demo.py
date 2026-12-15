"""Demonstrates root_agent discovery, auto tool schemas, trace view, and output_key state."""

from __future__ import annotations

import json
import re
from typing import Any

from adk_core import Agent, LocalRunner, load_root_agent
import my_agent.agent as agent_module


def simulated_billing_model(
    _agent: Agent,
    user_message: str,
    _schemas: list[dict[str, Any]],
    ctx: dict[str, Any],
) -> dict[str, Any]:
    """Simulate LLM reasoning: inspect account -> inspect invoices -> write final answer."""
    history = ctx["history"]
    match = re.search(r"ACC-\d+", user_message)
    account_id = match.group(0) if match else "ACC-100"

    if len(history) == 0:
        return {"type": "tool_call", "name": "lookup_account", "args": {"account_id": account_id}}
    if len(history) == 1 and "invoice" in user_message.lower():
        return {"type": "tool_call", "name": "list_invoices", "args": {"account_id": account_id}}

    acct = history[0]["result"]
    inv_note = f" Invoices: {history[1]['result']['invoices']}." if len(history) > 1 else ""
    return {
        "type": "final",
        "text": (
            f"Account {acct['account_id']} ({acct.get('customer', 'Unknown')}) "
            f"status is {acct['status']} with balance ${acct.get('balance_usd', 0):.2f}.{inv_note}"
        ),
    }


def run_demo() -> dict[str, Any]:
    """Load `root_agent`, inspect generated tool schemas, and execute a local runner turn."""
    discovered = load_root_agent(agent_module)
    runner = LocalRunner(agent=discovered, model_fn=simulated_billing_model)
    result = runner.run("Check balance and invoices for ACC-100")

    return {
        "root_agent_name": discovered.name,
        "model": discovered.model,
        "output_key": discovered.output_key,
        "generated_tool_schemas": [s["name"] for s in discovered.tool_schemas()],
        "trace_steps": [ev.kind for ev in result["trace"]],
        "session_state": result["session_state"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
