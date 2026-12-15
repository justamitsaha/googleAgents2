"""Async demo showcasing {key} templating, output_key, state_delta, Contexts, and scopes."""

from __future__ import annotations

import asyncio
import json
import time

from state_scratchpad import (
    CallbackContext,
    Event,
    EventActions,
    LlmAgent,
    StateAwareSessionService,
    ToolContext,
)


def _before_call(ctx: CallbackContext) -> None:
    ctx.state["temp:last_operation_status"] = "prechecked"
    ctx.state["user_action_count"] = ctx.state.get("user_action_count", 0) + 1


def _record_tool(ctx: ToolContext) -> str:
    status = ctx.state.get("temp:last_operation_status", "unknown")
    ctx.state["temp:tool_verified"] = True
    return f"verified:{status}"


async def run_demo() -> dict[str, object]:
    """Exercise all three ADK state update mechanisms and scoped persistence."""
    service = StateAwareSessionService()

    # Mechanism 1: {key} templating + output_key
    story_session = await service.create_session(
        app_name="story_app",
        user_id="user1",
        state={"topic": "moonlight", "app:tier": "partner"},
    )
    greeter = LlmAgent(
        name="StoryGreeter",
        instruction="Write a short greeting around theme: {topic}.",
        output_key="last_greeting",
    )
    greet_res = await greeter.run_invocation(service, story_session)

    # Mechanism 2: Explicit EventActions(state_delta=...) matching lesson snippet
    manual_session = await service.create_session(
        app_name="state_app_manual",
        user_id="user2",
        session_id="session2",
        state={"user:login_count": 0, "task_status": "idle"},
    )
    now = time.time()
    delta = {
        "task_status": "active",
        "user:login_count": manual_session.state.get("user:login_count", 0) + 1,
        "user:last_login_ts": round(now, 2),
        "temp:validation_needed": True,
    }
    await service.append_event(
        manual_session,
        Event(
            invocation_id="inv_login_update",
            author="system",
            actions=EventActions(state_delta=delta),
            timestamp=now,
        ),
    )
    updated_manual = await service.get_session(
        app_name="state_app_manual", user_id="user2", session_id="session2"
    )

    # Cross-session user: sharing
    user2_next = await service.create_session(app_name="state_app_manual", user_id="user2", session_id="session3")

    # Mechanism 3: CallbackContext + ToolContext
    ctx_session = await service.create_session(app_name="ctx_app", user_id="user3")
    ctx_agent = LlmAgent(
        name="ContextRunner",
        instruction="Execute checked action",
        on_before_agent_call=_before_call,
        tools=[_record_tool],
    )
    ctx_res = await ctx_agent.run_invocation(service, ctx_session)

    return {
        "output_key_state": story_session.state["last_greeting"],
        "rendered_instruction": greet_res["rendered_instruction"],
        "manual_state_after_event": dict(updated_manual.state),
        "temp_persisted": "temp:validation_needed" in updated_manual.state,
        "cross_session_user_login_count": user2_next.state.get("user:login_count"),
        "ctx_invocation_temp": ctx_res["invocation_saw_temp"],
        "ctx_persisted_state": dict(ctx_session.state),
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_demo()), indent=2))
