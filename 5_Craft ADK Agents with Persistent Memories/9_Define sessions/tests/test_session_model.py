"""Unit tests mapped 1-to-1 to specs/session-model.md Gherkin scenarios."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from session_lifecycle_demo import run_demo  # noqa: E402
from session_model import (  # noqa: E402
    InMemorySessionStore,
    JsonFileSessionStore,
    MockGeminiClient,
    SessionEvent,
    StatelessAgentRunner,
)


class SessionModelTests(unittest.TestCase):
    """Offline tests verifying Session Events, Working State, and stateless replay."""

    def test_scenario_isolated_sessions_per_user(self) -> None:
        store = InMemorySessionStore()
        store.create_session("user-1", "sess-a")
        store.create_session("user-1", "sess-b")

        runner = StatelessAgentRunner(store)
        runner.run_turn("sess-a", "add espresso-beans")

        sess_a = store.load_session("sess-a")
        sess_b = store.load_session("sess-b")
        self.assertGreater(len(sess_a.events), 0)
        self.assertEqual(sess_a.state["cart"], ["espresso-beans"])
        self.assertEqual(sess_b.events, [])
        self.assertEqual(sess_b.state, {})

    def test_scenario_event_types_and_working_memory_state(self) -> None:
        store = InMemorySessionStore()
        store.create_session("user-1", "sess-cart")
        runner = StatelessAgentRunner(store)

        result = runner.run_turn("sess-cart", "add espresso-beans")
        stored = store.load_session("sess-cart")
        self.assertEqual(
            [e.event_type for e in stored.events],
            ["user_input", "tool_call", "tool_output", "agent_response"],
        )
        self.assertEqual(result["state"]["cart"], ["espresso-beans"])

    def test_scenario_gemini_contents_full_history_replay(self) -> None:
        store = InMemorySessionStore()
        store.create_session("user-1", "sess-geo")
        client = MockGeminiClient()
        runner = StatelessAgentRunner(store, client=client)

        t1 = runner.run_turn("sess-geo", "What is the capital of France?")
        t2 = runner.run_turn("sess-geo", "And its population?")

        self.assertEqual(t1["sent_contents_count"], 1)
        self.assertEqual(t2["sent_contents_count"], 3)  # user1 + model1 + user2
        second_payload = client.models.recorded_requests[1]["contents"]
        self.assertEqual([entry["role"] for entry in second_payload], ["user", "model", "user"])
        self.assertTrue(all(entry["parts"] for entry in second_payload))
        self.assertIn("2.1 million", t2["reply"])

    def test_scenario_stateless_continuity_across_restarts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "sessions.json"
            client = MockGeminiClient()

            # Worker 1 runs turn 1 then exits
            w1 = StatelessAgentRunner(JsonFileSessionStore(db_path), client=client)
            w1.store.create_session("user-1", "sess-persist")
            w1.run_turn("sess-persist", "What is the capital of France?")

            # Worker 2 starts fresh against same persistent file
            w2 = StatelessAgentRunner(JsonFileSessionStore(db_path), client=client)
            t2 = w2.run_turn("sess-persist", "And its population?")
            self.assertEqual(t2["sent_contents_count"], 3)
            self.assertIn("2.1 million", t2["reply"])

        # Separate InMemorySessionStore instance cannot see another instance's sessions
        dev_1 = InMemorySessionStore()
        dev_1.create_session("user-1", "ephemeral")
        dev_2 = InMemorySessionStore()
        with self.assertRaises(KeyError):
            dev_2.load_session("ephemeral")

    def test_scenario_rejects_invalid_roles_and_missing_sessions(self) -> None:
        store = InMemorySessionStore()
        with self.assertRaises(KeyError):
            store.load_session("missing-session")
        with self.assertRaises(ValueError):
            SessionEvent(event_type="user_input", role="admin", parts=[{"text": "hi"}])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["turn1_sent_contents"], 1)
        self.assertEqual(summary["turn2_sent_contents"], 3)
        self.assertEqual(summary["cart_session_state"], {"cart": ["espresso-beans"]})
        self.assertEqual(summary["cart_session_event_count"], 4)
        self.assertEqual(summary["france_session_state"], {})
        self.assertFalse(summary["in_memory_survived_restart"])


if __name__ == "__main__":
    unittest.main()
