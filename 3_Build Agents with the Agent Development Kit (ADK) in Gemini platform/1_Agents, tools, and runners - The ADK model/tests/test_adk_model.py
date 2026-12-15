"""Unit tests mapped to specs/adk-billing-agent.md."""

from __future__ import annotations

import types
import unittest
from dataclasses import dataclass

from adk_core import (
    Agent,
    LocalRunner,
    ModelCompatibilityError,
    build_tool_schema,
    load_root_agent,
)
from adk_runner_demo import run_demo, simulated_billing_model
import my_agent.agent as agent_module
from my_agent.agent import list_invoices, lookup_account


@dataclass
class DummySchema:
    status: str


class AdkModelTests(unittest.TestCase):
    """Validates ADK Agent configuration, schema generation, root_agent discovery, and Runner."""

    def test_scenario_agent_requires_name_model_and_instruction(self) -> None:
        with self.assertRaises(ValueError):
            Agent(name="", model="gemini-flash-latest", instruction="Help")
        with self.assertRaises(ValueError):
            Agent(name="billing", model="", instruction="Help")
        with self.assertRaises(ValueError):
            Agent(name="billing", model="gemini-flash-latest", instruction="")

        valid = Agent(name="billing", model="gemini-flash-latest", instruction="Help with billing.")
        self.assertEqual(valid.name, "billing")

    def test_scenario_tool_schema_built_from_signature_and_docstring(self) -> None:
        schema = build_tool_schema(lookup_account)
        self.assertEqual(schema["name"], "lookup_account")
        self.assertIn("Retrieves the current balance", schema["description"])
        self.assertEqual(schema["parameters"]["properties"]["account_id"]["type"], "string")
        self.assertEqual(schema["parameters"]["required"], ["account_id"])

        inv_schema = build_tool_schema(list_invoices)
        self.assertEqual(inv_schema["name"], "list_invoices")

    def test_scenario_runner_discovers_root_agent_or_fails_when_missing(self) -> None:
        discovered = load_root_agent(agent_module)
        self.assertEqual(discovered.name, "billing_agent")

        empty_mod = types.ModuleType("missing_root")
        with self.assertRaises(LookupError):
            load_root_agent(empty_mod)

    def test_scenario_runner_dispatches_tools_records_trace_and_sets_output_key(self) -> None:
        runner = LocalRunner(agent=agent_module.root_agent, model_fn=simulated_billing_model)
        session_state: dict = {}
        result = runner.run("Check balance and invoices for ACC-100", session_state=session_state)

        kinds = [ev.kind for ev in result["trace"]]
        self.assertEqual(
            kinds,
            [
                "model_call",
                "tool_call",
                "tool_result",
                "model_call",
                "tool_call",
                "tool_result",
                "model_call",
                "final_response",
            ],
        )
        self.assertIn("billing_response", session_state)
        self.assertIn("420.50", session_state["billing_response"])

    def test_scenario_output_schema_and_tools_compatibility_guard(self) -> None:
        with self.assertRaises(ModelCompatibilityError):
            Agent(
                name="strict_billing",
                model="gemini-flash-latest",
                instruction="Help",
                tools=[lookup_account],
                output_schema=DummySchema,
            )

    def test_demo_executes_cleanly(self) -> None:
        out = run_demo()
        self.assertEqual(out["root_agent_name"], "billing_agent")
        self.assertEqual(out["generated_tool_schemas"], ["lookup_account", "list_invoices"])


if __name__ == "__main__":
    unittest.main()
