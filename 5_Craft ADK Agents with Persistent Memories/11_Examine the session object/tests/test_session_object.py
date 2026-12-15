"""Async unit tests mapped 1-to-1 to specs/session-object.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from inspect_session_demo import run_demo  # noqa: E402
from session_object import Event, InMemorySessionService  # noqa: E402


class SessionObjectTests(unittest.IsolatedAsyncioTestCase):
    """Offline async tests covering ADK Session properties and InMemorySessionService."""

    async def test_scenario_create_session_inspects_properties(self) -> None:
        service = InMemorySessionService()
        sess = await service.create_session(
            app_name="my_app",
            user_id="example_user",
            state={"initial_key": "initial_value"},
        )
        self.assertTrue(isinstance(sess.id, str) and len(sess.id) > 0)
        self.assertEqual(sess.app_name, "my_app")
        self.assertEqual(sess.user_id, "example_user")
        self.assertEqual(sess.state, {"initial_key": "initial_value"})
        self.assertEqual(sess.events, [])
        self.assertIsInstance(sess.last_update_time, float)
        self.assertGreater(sess.last_update_time, 0.0)

    async def test_scenario_namespace_partitioning_by_app_and_user(self) -> None:
        service = InMemorySessionService()
        s_alpha = await service.create_session(
            app_name="app_alpha",
            user_id="example_user",
            session_id="thread-1",
            state={"env": "alpha"},
        )
        s_beta = await service.create_session(
            app_name="app_beta",
            user_id="example_user",
            session_id="thread-1",
            state={"env": "beta"},
        )
        self.assertNotEqual(s_alpha.state, s_beta.state)
        alpha_list = await service.list_sessions(app_name="app_alpha", user_id="example_user")
        self.assertEqual([s.app_name for s in alpha_list], ["app_alpha"])

    async def test_scenario_append_event_updates_history_state_and_timestamp(self) -> None:
        service = InMemorySessionService()
        sess = await service.create_session(app_name="my_app", user_id="example_user")
        t0 = sess.last_update_time

        e1 = Event(author="user", event_type="user_input", content="Hi", timestamp=t0 + 1.5)
        e2 = Event(
            author="agent",
            event_type="tool_action",
            content="add_item",
            state_delta={"step": 1},
            timestamp=t0 + 2.5,
        )
        await service.append_event(sess, e1)
        await service.append_event(sess, e2)

        self.assertEqual(len(sess.events), 2)
        self.assertEqual(sess.state["step"], 1)
        self.assertAlmostEqual(sess.last_update_time, t0 + 2.5)

    async def test_scenario_get_list_and_delete_session_lifecycle(self) -> None:
        service = InMemorySessionService()
        sess = await service.create_session(app_name="my_app", user_id="example_user")
        fetched = await service.get_session(app_name="my_app", user_id="example_user", session_id=sess.id)
        self.assertIs(fetched, sess)

        await service.delete_session(app_name="my_app", user_id="example_user", session_id=sess.id)
        self.assertIsNone(
            await service.get_session(app_name="my_app", user_id="example_user", session_id=sess.id)
        )
        self.assertEqual(await service.list_sessions(app_name="my_app", user_id="example_user"), [])

    async def test_scenario_rejects_duplicate_and_missing_sessions(self) -> None:
        service = InMemorySessionService()
        await service.create_session(app_name="my_app", user_id="example_user", session_id="dup-id")
        with self.assertRaises(ValueError):
            await service.create_session(app_name="my_app", user_id="example_user", session_id="dup-id")
        with self.assertRaises(KeyError):
            await service.delete_session(app_name="my_app", user_id="example_user", session_id="unknown")

    async def test_demo_runs_cleanly(self) -> None:
        summary = await run_demo()
        self.assertEqual(summary["initial"]["app_name"], "my_app")
        self.assertEqual(summary["initial"]["events_count"], 0)
        self.assertEqual(summary["after_event"]["events_count"], 1)
        self.assertEqual(summary["after_event"]["state"], {"initial_key": "initial_value", "mode": "compact"})
        self.assertEqual(summary["remaining_after_delete"], [])


if __name__ == "__main__":
    unittest.main()
