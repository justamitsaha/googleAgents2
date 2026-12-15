"""Async unit tests mapped 1-to-1 to specs/session-service-backends.md Gherkin scenarios."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from session_backends_demo import _echo_turn_agent, run_demo  # noqa: E402
from session_service_backends import (  # noqa: E402
    DatabaseSessionService,
    Event,
    EventActions,
    InMemorySessionService,
    Runner,
    VertexAiSessionService,
)


class SessionServiceBackendsTests(unittest.IsolatedAsyncioTestCase):
    """Offline verification of InMemory, SQLite Database, VertexAi SessionServices, and Runner."""

    async def test_scenario_backend_portability_across_runner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_url = f"sqlite+aiosqlite:///{(Path(tmp) / 'portable.db').as_posix()}"
            services = [
                InMemorySessionService(),
                DatabaseSessionService(db_url=db_url),
                VertexAiSessionService(
                    project="cymbal-prod",
                    location="us-central1",
                    staging_bucket="gs://cymbal-staging",
                    reasoning_engine_id="eng-1",
                ),
            ]
            for idx, svc in enumerate(services):
                runner = Runner("app", svc, _echo_turn_agent)
                t1 = await runner.run_turn(user_id="u1", user_message="msg1", session_id=f"s-{idx}")
                t2 = await runner.run_turn(user_id="u1", user_message="msg2", session_id=f"s-{idx}")
                self.assertEqual(t1["state"]["turns"], 1)
                self.assertEqual(t2["state"]["turns"], 2)
                self.assertEqual(t2["event_count"], 4)

    async def test_scenario_database_session_service_persists_across_restarts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_url = f"sqlite+aiosqlite:///{(Path(tmp) / 'my_agent_data.db').as_posix()}"
            svc1 = DatabaseSessionService(db_url=db_url)
            r1 = Runner("my_app", svc1, _echo_turn_agent)
            await r1.run_turn(user_id="u42", user_message="First message", session_id="persist-1")

            svc2 = DatabaseSessionService(db_url=db_url)
            resumed = await svc2.get_session(app_name="my_app", user_id="u42", session_id="persist-1")
            self.assertIsNotNone(resumed)
            self.assertEqual(resumed.state, {"turns": 1})
            self.assertEqual(len(resumed.events), 2)
            self.assertEqual(svc2.inspect_table_counts(), {"sessions": 1, "events": 2})

    async def test_scenario_vertex_ai_validates_required_gcp_settings(self) -> None:
        with self.assertRaises(ValueError):
            VertexAiSessionService(
                project="",
                location="us-central1",
                staging_bucket="gs://ok",
                reasoning_engine_id="eng-1",
            )
        with self.assertRaises(ValueError):
            VertexAiSessionService(
                project="proj",
                location="us-central1",
                staging_bucket="not-gcs",
                reasoning_engine_id="eng-1",
            )
        with self.assertRaises(ValueError):
            VertexAiSessionService(
                project="proj",
                location="us-central1",
                staging_bucket="gs://ok",
                reasoning_engine_id="",
            )

        svc = VertexAiSessionService(
            project="proj",
            location="us-central1",
            staging_bucket="gs://ok",
            reasoning_engine_id="eng-7",
        )
        self.assertEqual(svc.runtime_resource, "projects/proj/locations/us-central1/reasoningEngines/eng-7")
        await svc.create_session(app_name="app", user_id="u1", session_id="s1")
        self.assertEqual(len(await svc.list_sessions(app_name="app", user_id="u1")), 1)

    async def test_scenario_seven_step_lifecycle_updates_timestamp_and_resumes(self) -> None:
        svc = InMemorySessionService()
        runner = Runner("app", svc, _echo_turn_agent)
        t1 = await runner.run_turn(user_id="u1", user_message="hello", session_id="s-life")

        sess = await svc.get_session(app_name="app", user_id="u1", session_id="s-life")
        ts1 = t1["last_update_time"]
        await svc.append_event(
            sess,
            Event(author="system", content="tick", actions=EventActions({"flag": True}), timestamp=ts1 + 5.0),
        )
        t2 = await runner.run_turn(user_id="u1", user_message="next", session_id="s-life")
        self.assertGreaterEqual(t2["last_update_time"], ts1 + 5.0)
        self.assertTrue(t2["state"]["flag"])
        self.assertEqual(t2["state"]["turns"], 2)

    async def test_scenario_delete_session_cleans_up_sql_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = DatabaseSessionService(f"sqlite:///{(Path(tmp) / 'cleanup.db').as_posix()}")
            runner = Runner("app", svc, _echo_turn_agent)
            await runner.run_turn(user_id="u1", user_message="keep then delete", session_id="s-del")
            self.assertEqual(svc.inspect_table_counts(), {"sessions": 1, "events": 2})

            await runner.close_session(user_id="u1", session_id="s-del")
            self.assertIsNone(await svc.get_session(app_name="app", user_id="u1", session_id="s-del"))
            self.assertEqual(svc.inspect_table_counts(), {"sessions": 0, "events": 0})

    async def test_demo_runs_cleanly(self) -> None:
        summary = await run_demo()
        self.assertEqual(summary["in_memory_turns"], 1)
        self.assertEqual(summary["sqlite_counts_before_delete"], {"sessions": 1, "events": 4})
        self.assertEqual(summary["sqlite_counts_after_delete"], {"sessions": 0, "events": 0})
        self.assertEqual(summary["vertex_event_count"], 2)


if __name__ == "__main__":
    unittest.main()
