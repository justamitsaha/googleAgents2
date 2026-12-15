"""Async unit tests mapped 1-to-1 to specs/session-state-scratchpad.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from state_scratchpad import (  # noqa: E402
    CallbackContext,
    Event,
    EventActions,
    LlmAgent,
    StateAwareSessionService,
    ToolContext,
)
from state_update_demo import run_demo  # noqa: E402


class StateScratchpadTests(unittest.IsolatedAsyncioTestCase):
    """Offline tests covering {key} templating, prefixes, and all 3 state update mechanisms."""

    async def test_scenario_instruction_templating_substitutes_and_validates(self) -> None:
        agent = LlmAgent(
            name="StoryGenerator",
            instruction="Write a short story about a cat, focusing on the theme: {topic}.",
        )
        rendered = agent.render_instruction({"topic": "space exploration"})
        self.assertEqual(
            rendered,
            "Write a short story about a cat, focusing on the theme: space exploration.",
        )
        with self.assertRaises(KeyError):
            agent.render_instruction({})

    async def test_scenario_output_key_persists_final_response(self) -> None:
        service = StateAwareSessionService()
        sess = await service.create_session(app_name="app", user_id="u1")
        greeter = LlmAgent(
            name="Greeter",
            instruction="Generate a short, friendly greeting.",
            output_key="last_greeting",
            responder=lambda _: "Welcome back!",
        )
        await greeter.run_invocation(service, sess)
        fetched = await service.get_session(app_name="app", user_id="u1", session_id=sess.id)
        self.assertEqual(fetched.state["last_greeting"], "Welcome back!")

    async def test_scenario_event_actions_state_delta_and_temp_discard(self) -> None:
        service = StateAwareSessionService()
        sess = await service.create_session(
            app_name="state_app_manual",
            user_id="user2",
            session_id="session2",
            state={"user:login_count": 0, "task_status": "idle"},
        )
        event = Event(
            invocation_id="inv_login_update",
            author="system",
            actions=EventActions(
                state_delta={
                    "task_status": "active",
                    "user:login_count": 1,
                    "user:last_login_ts": 100.0,
                    "temp:validation_needed": True,
                }
            ),
            timestamp=100.0,
        )
        await service.append_event(sess, event)
        updated = await service.get_session(
            app_name="state_app_manual", user_id="user2", session_id="session2"
        )
        self.assertEqual(updated.state["task_status"], "active")
        self.assertEqual(updated.state["user:login_count"], 1)
        self.assertEqual(updated.state["user:last_login_ts"], 100.0)
        self.assertNotIn("temp:validation_needed", updated.state)

    async def test_scenario_user_and_app_scope_sharing_boundaries(self) -> None:
        service = StateAwareSessionService()
        s_a = await service.create_session(
            app_name="shared_app",
            user_id="user2",
            session_id="session-a",
            state={"user:theme": "dark", "app:version": "2.0", "cart": ["book"]},
        )
        self.assertEqual(s_a.state["cart"], ["book"])

        s_b = await service.create_session(app_name="shared_app", user_id="user2", session_id="session-b")
        self.assertEqual(s_b.state["user:theme"], "dark")
        self.assertEqual(s_b.state["app:version"], "2.0")
        self.assertNotIn("cart", s_b.state)

        s_c = await service.create_session(app_name="shared_app", user_id="user3", session_id="session-c")
        self.assertEqual(s_c.state["app:version"], "2.0")
        self.assertNotIn("user:theme", s_c.state)

    async def test_scenario_callback_and_tool_context_temp_within_invocation(self) -> None:
        seen_in_tool: dict[str, object] = {}

        def before_cb(ctx: CallbackContext) -> None:
            ctx.state["user_action_count"] = ctx.state.get("user_action_count", 0) + 1
            ctx.state["temp:last_operation_status"] = "success"

        def run_tool(ctx: ToolContext) -> str:
            seen_in_tool["status"] = ctx.state.get("temp:last_operation_status")
            ctx.state["temp:tool_flag"] = True
            return str(seen_in_tool["status"])

        service = StateAwareSessionService()
        sess = await service.create_session(app_name="ctx_app", user_id="u1")
        agent = LlmAgent(
            name="CtxAgent",
            instruction="Run",
            on_before_agent_call=before_cb,
            tools=[run_tool],
        )
        res = await agent.run_invocation(service, sess)

        self.assertEqual(seen_in_tool["status"], "success")
        self.assertEqual(res["invocation_saw_temp"]["temp:last_operation_status"], "success")
        self.assertEqual(sess.state["user_action_count"], 1)
        self.assertNotIn("temp:last_operation_status", sess.state)
        self.assertNotIn("temp:tool_flag", sess.state)

    async def test_demo_runs_cleanly(self) -> None:
        summary = await run_demo()
        self.assertEqual(
            summary["rendered_instruction"],
            "Write a short greeting around theme: moonlight.",
        )
        self.assertFalse(summary["temp_persisted"])
        self.assertEqual(summary["cross_session_user_login_count"], 1)
        self.assertEqual(summary["ctx_persisted_state"], {"user_action_count": 1})


if __name__ == "__main__":
    unittest.main()
