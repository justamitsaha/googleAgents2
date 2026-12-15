"""Unit tests mapped to specs/tools-context-state.md."""

from __future__ import annotations

import unittest
from typing import Any

import state_keys as K
from adk_context_runtime import (
    BasePlugin,
    CallbackContext,
    GuardedAgent,
    GuardedRunner,
    LlmRequest,
    LlmResponse,
    ManagedStateView,
    StateStore,
    ToolContext,
    build_tool_schema,
    render_instruction,
)
from support_context_demo import LoggingPlugin, block_restricted, fetch_account, run_demo, support_model


class ToolsContextAndStateTests(unittest.TestCase):
    """Validates Lesson 2 tool schemas, ToolContext, state scopes, callbacks, and plugins."""

    def test_scenario_tool_context_omitted_from_model_schema(self) -> None:
        schema = build_tool_schema(fetch_account)
        self.assertIn("account_id", schema["parameters"]["properties"])
        self.assertNotIn("tool_context", schema["parameters"]["properties"])
        self.assertEqual(schema["parameters"]["required"], ["account_id"])

    def test_scenario_tool_context_authorization_artifacts_and_actions(self) -> None:
        store = StateStore()
        store.session_states["s1"] = {K.SESSION_USER_ID: "ACC-100"}
        view, _ = store.open_invocation_view("u1", "s1")
        artifacts: dict[str, bytes] = {}
        ctx = ToolContext(state=view, artifacts=artifacts)

        denied = fetch_account("ACC-999", ctx)
        self.assertEqual(denied["error"], "Access denied.")

        ok = fetch_account("ACC-100", ctx)
        self.assertEqual(ok["balance_usd"], 420.50)
        self.assertTrue(ctx.actions.skip_summarization)
        self.assertIn("ACC-100-statement.bin", artifacts)
        self.assertTrue(ctx.load_artifact("ACC-100-statement.bin").startswith(b"Q3 Ledger"))

        ctx.actions.transfer_to_agent = "escalation_agent"
        ctx.actions.escalate = True
        ctx.request_credential({"provider": "erp"})
        self.assertEqual(ctx.get_auth_response("erp"), "oauth-token-for:erp")

    def test_scenario_state_prefixes_and_instruction_templates(self) -> None:
        store = StateStore()
        store.app_state[K.APP_TIER] = "Pro"
        store.user_states["u1"] = {K.USER_NAME: "Priya"}
        view, _ = store.open_invocation_view("u1", "s1")
        view[K.TEMP_TRACE_ID] = "trace-123"
        view[K.BILLING_RESPONSE] = "Done"

        rendered = render_instruction(
            "Helping {user:name} ({user:language?}) on tier {app:tier}",
            view,
        )
        self.assertEqual(rendered, "Helping Priya () on tier Pro")

        persisted = store.commit_invocation("u1", "s1", view)
        self.assertNotIn(K.TEMP_TRACE_ID, persisted)
        self.assertEqual(store.session_states["s1"][K.BILLING_RESPONSE], "Done")

        next_view, _ = store.open_invocation_view("u1", "s1")
        self.assertIsNone(next_view.get(K.TEMP_TRACE_ID))

    def test_scenario_before_model_callback_short_circuits_restricted(self) -> None:
        model_calls = 0

        def spy_model(_req: LlmRequest, _s: list, _h: list) -> LlmResponse:
            nonlocal model_calls
            model_calls += 1
            return LlmResponse(text="Should not run")

        agent = GuardedAgent(
            name="guarded",
            instruction="Help",
            before_model_callback=block_restricted,
        )
        runner = GuardedRunner(agent=agent, model_fn=spy_model)
        out = runner.run("u1", "s1", "Please inspect RESTRICTED data")
        self.assertEqual(model_calls, 0)
        self.assertEqual(out["response"], "That request can't be processed.")

    def test_scenario_plugin_precedence_and_lifetime_accumulation(self) -> None:
        order: list[str] = []

        class OrderPlugin(BasePlugin):
            def __init__(self) -> None:
                super().__init__(name="order")
                self.run_counter = 0

            def before_tool_callback(
                self, tool_name: str, _args: dict[str, Any], _ctx: ToolContext
            ) -> dict[str, Any] | None:
                self.run_counter += 1
                order.append(f"plugin:{tool_name}")
                return None

        store = StateStore()
        store.user_states["u1"] = {K.USER_NAME: "Priya"}
        store.app_state[K.APP_TIER] = "Enterprise"
        store.session_states["s1"] = {K.SESSION_USER_ID: "ACC-100"}

        plugin = OrderPlugin()
        agent = GuardedAgent(
            name="support",
            instruction="Helping {user:name} {app:tier} {user:language?}",
            tools=[fetch_account],
            before_tool_callback=lambda name, _a, _c: order.append(f"agent:{name}") or None,
        )
        runner = GuardedRunner(agent=agent, model_fn=support_model, state_store=store, plugins=[plugin])

        runner.run("u1", "s1", "Check ACC-100")
        runner.run("u1", "s1", "Check ACC-100 again")

        self.assertEqual(
            order,
            ["plugin:fetch_account", "agent:fetch_account", "plugin:fetch_account", "agent:fetch_account"],
        )
        self.assertEqual(plugin.run_counter, 2)

    def test_demo_runs_cleanly(self) -> None:
        out = run_demo()
        self.assertTrue(out["temp_cleared_from_persisted_deltas"])
        self.assertTrue(out["skip_summarization_flag"])
        self.assertEqual(out["blocked_response"], "That request can't be processed.")
        self.assertEqual(out["plugin_total_tool_calls"], 1)


if __name__ == "__main__":
    unittest.main()
