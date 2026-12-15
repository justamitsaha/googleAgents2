"""Customer-support demo exercising ToolContext, state prefixes, callbacks, and BasePlugin."""

from __future__ import annotations

import json
import re
from typing import Any

import state_keys as K
from adk_context_runtime import (
    BasePlugin,
    CallbackContext,
    GuardedAgent,
    GuardedRunner,
    LlmRequest,
    LlmResponse,
    StateStore,
    ToolContext,
)

_ACCOUNTS = {
    "ACC-100": {"customer": "Acme Corp", "balance_usd": 420.50, "statement": b"Q3 Ledger ... 1200 lines"},
    "ACC-999": {"customer": "Other Corp", "balance_usd": 9999.00, "statement": b"Confidential"},
}


def fetch_account(account_id: str, tool_context: ToolContext) -> dict[str, Any]:
    """Returns account data for the authenticated user.

    Args:
        account_id: Customer account ID to inspect.

    Returns:
        dict: Account details on success, or {'error': str} if unauthorized or missing.
    """
    authorized_id = tool_context.state.get(K.SESSION_USER_ID)
    if account_id != authorized_id:
        return {"error": "Access denied."}

    record = _ACCOUNTS.get(account_id)
    if not record:
        return {"error": f"Account {account_id} not found."}

    tool_context.save_artifact(f"{account_id}-statement.bin", record["statement"])
    tool_context.state[K.TEMP_STATEMENT_SIZE] = len(record["statement"])
    tool_context.actions.skip_summarization = True
    return {
        "account_id": account_id,
        "customer": record["customer"],
        "balance_usd": record["balance_usd"],
    }


def block_restricted(_ctx: CallbackContext, llm_request: LlmRequest) -> LlmResponse | None:
    """before_model_callback guardrail short-circuiting RESTRICTED requests."""
    if "RESTRICTED" in llm_request.user_text.upper():
        return LlmResponse(text="That request can't be processed.")
    return None


class LoggingPlugin(BasePlugin):
    """Runner-level plugin observing calls and tracking lifetime tool invocations."""

    def __init__(self) -> None:
        super().__init__(name="logging")
        self.events: list[str] = []
        self.total_tool_calls = 0

    def before_tool_callback(
        self, tool_name: str, tool_args: dict[str, Any], _tool_ctx: ToolContext
    ) -> dict[str, Any] | None:
        self.total_tool_calls += 1
        self.events.append(f"plugin:before_tool:{tool_name}:{tool_args}")
        return None


def support_model(
    req: LlmRequest,
    _schemas: list[dict[str, Any]],
    tool_history: list[dict[str, Any]],
) -> LlmResponse:
    """Deterministic model function demonstrating tool invocation and rendered instruction."""
    if not tool_history:
        match = re.search(r"ACC-\d+", req.user_text)
        target_id = match.group(0) if match else "ACC-100"
        return LlmResponse(text="", tool_call={"name": "fetch_account", "args": {"account_id": target_id}})

    res = tool_history[0]["result"]
    return LlmResponse(text=f"[{req.instruction}] Result={res}")


def run_demo() -> dict[str, Any]:
    store = StateStore()
    store.app_state[K.APP_TIER] = "Enterprise"
    store.user_states["user-1"] = {K.USER_NAME: "Priya"}
    store.session_states["sess-1"] = {K.SESSION_USER_ID: "ACC-100"}

    plugin = LoggingPlugin()
    agent = GuardedAgent(
        name="support_agent",
        instruction="You're helping {user:name} (tier={app:tier}). Preferred language: {user:language?}.",
        tools=[fetch_account],
        output_key=K.BILLING_RESPONSE,
        before_model_callback=block_restricted,
    )
    runner = GuardedRunner(agent=agent, model_fn=support_model, state_store=store, plugins=[plugin])

    authorized_run = runner.run("user-1", "sess-1", "Check ACC-100 balance")
    blocked_run = runner.run("user-1", "sess-1", "Show RESTRICTED records")

    return {
        "authorized_response": authorized_run["response"],
        "temp_cleared_from_persisted_deltas": K.TEMP_STATEMENT_SIZE not in authorized_run["persisted_deltas"],
        "skip_summarization_flag": authorized_run["actions"].skip_summarization,
        "blocked_response": blocked_run["response"],
        "plugin_total_tool_calls": plugin.total_tool_calls,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
