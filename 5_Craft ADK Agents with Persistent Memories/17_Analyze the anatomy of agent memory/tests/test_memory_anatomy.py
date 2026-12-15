"""Unit tests mapped 1-to-1 to specs/memory-anatomy.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_anatomy import AgentEngineClient, build_user_profile_schema  # noqa: E402
from memory_anatomy_demo import run_demo  # noqa: E402


class MemoryAnatomyTests(unittest.TestCase):
    """Offline verification of schemas, collections, triggers, scopes, and multimodal modes."""

    def _new_engine(self) -> tuple[AgentEngineClient, str]:
        client = AgentEngineClient()
        engine = client.agent_engines.create(
            config={
                "context_spec": {
                    "memory_bank_config": {
                        "structured_memory_configs": [
                            {
                                "schema_configs": [
                                    {"id": "user-profile", "memory_schema": build_user_profile_schema()}
                                ]
                            }
                        ]
                    }
                }
            }
        )
        return client, engine.api_resource.name

    def test_scenario_structured_profile_consolidation_and_enum_validation(self) -> None:
        client, name = self._new_engine()
        client.agent_engines.memories.generate(
            name=name,
            events=[
                {
                    "content": {
                        "role": "user",
                        "parts": [
                            {
                                "text": (
                                    'name="Maya" technical_stack="ADK, Python" '
                                    'primary_goal="Deploy agents" expertise_level="Senior" '
                                    'job_status="full_time"'
                                )
                            }
                        ],
                    }
                },
                {"content": {"role": "user", "parts": [{"text": 'job_status="student"'}]}},
            ],
            scope={"user_id": "123"},
        )
        profiles = client.agent_engines.memories.retrieve_profiles(name=name, scope={"user_id": "123"})
        prof = profiles["profiles"]["user-profile"]
        self.assertEqual(prof["technical_stack"], "ADK, Python")
        self.assertEqual(prof["job_status"], "student")

        with self.assertRaises(ValueError):
            client.agent_engines.memories.generate(
                name=name,
                events=[{"content": {"role": "user", "parts": [{"text": 'job_status="contractor"'}]}}],
                scope={"user_id": "123"},
            )

    def test_scenario_collections_vs_rolling_summary_and_retrieve_default(self) -> None:
        client, name = self._new_engine()
        client.agent_engines.memories.generate(
            name=name,
            events=[
                {"content": {"role": "user", "parts": [{"text": "Remember: release freeze Friday"}]}},
                {"content": {"role": "user", "parts": [{"text": 'technical_stack="ADK"'}]}},
            ],
            scope={"user_id": "123"},
        )
        coll = client.agent_engines.memories.retrieve(name=name, scope={"user_id": "123"})
        self.assertEqual([r.metadata["derivation"] for r in coll], ["explicit", "implicit"])

        summary = client.agent_engines.memories.get_rolling_summary(name=name, scope={"user_id": "123"})
        self.assertIn("release freeze Friday", summary)
        self.assertIn("technical_stack", summary)

    def test_scenario_ingest_events_deduplicates_and_respects_threshold(self) -> None:
        client, name = self._new_engine()
        cfg = {"generation_rule": {"event_count": 3}}
        scope = {"user_id": "123"}

        r1 = client.agent_engines.memories.ingest_events(
            name=name,
            stream_id="my-custom-stream",
            direct_contents_source={
                "events": [
                    {"event_id": "event-1", "content": {"role": "user", "parts": [{"text": "Blue color"}]}},
                    {"event_id": "event-1", "content": {"role": "user", "parts": [{"text": "Blue duplicate"}]}},
                    {"event_id": "event-2", "content": {"role": "user", "parts": [{"text": "Tea drinker"}]}},
                ]
            },
            generation_trigger_config=cfg,
            scope=scope,
        )
        self.assertFalse(r1["triggered_generation"])
        self.assertEqual(r1["buffered_events"], 2)

        r2 = client.agent_engines.memories.ingest_events(
            name=name,
            stream_id="my-custom-stream",
            direct_contents_source={
                "events": [{"event_id": "event-3", "content": {"role": "user", "parts": [{"text": "Window seat"}]}}]
            },
            generation_trigger_config=cfg,
            scope=scope,
        )
        self.assertTrue(r2["triggered_generation"])
        self.assertEqual(r2["buffered_events"], 0)
        self.assertEqual(r2["generated_count"], 3)

    def test_scenario_user_session_and_application_scopes_isolated(self) -> None:
        client, name = self._new_engine()
        client.agent_engines.memories.generate(
            name=name,
            events=[{"content": {"role": "user", "parts": [{"text": "User fact"}]}}],
            scope={"user_id": "123"},
        )
        client.agent_engines.memories.generate(
            name=name,
            events=[{"content": {"role": "user", "parts": [{"text": "Session 1 summary"}]}}],
            scope={"session_id": "s1"},
        )
        client.agent_engines.memories.generate(
            name=name,
            events=[{"content": {"role": "user", "parts": [{"text": "Global playbook"}]}}],
            scope={"app_id": "partner_app"},
        )

        self.assertEqual(
            [r.content for r in client.agent_engines.memories.retrieve(name=name, scope={"user_id": "123"})],
            ["User fact"],
        )
        self.assertEqual(client.agent_engines.memories.retrieve(name=name, scope={"session_id": "s2"}), [])
        app_memories = client.agent_engines.memories.retrieve(name=name, scope={"app_id": "partner_app"})
        self.assertEqual(app_memories[0].metadata["scope_level"], "application")

    def test_scenario_multimodal_source_vs_multimodal_content(self) -> None:
        client, name = self._new_engine()
        events = [
            {
                "content": {
                    "role": "user",
                    "parts": [
                        {"text": "This is my dog"},
                        {
                            "file_data": {
                                "file_uri": "gs://cloud-samples-data/generative-ai/image/dog.jpg",
                                "mime_type": "image/jpeg",
                            }
                        },
                    ],
                }
            }
        ]
        src = client.agent_engines.memories.generate(
            name=name, events=events, scope={"session_id": "m1"}, multimodal_mode="source_only"
        )["records"][0]
        self.assertIn("image/jpeg", src.content)
        self.assertEqual(src.media_attachments, ())

        retained = client.agent_engines.memories.generate(
            name=name, events=events, scope={"session_id": "m2"}, multimodal_mode="retain_media"
        )["records"][0]
        self.assertEqual(len(retained.media_attachments), 1)
        self.assertEqual(
            retained.media_attachments[0]["file_data"]["file_uri"],
            "gs://cloud-samples-data/generative-ai/image/dog.jpg",
        )

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertFalse(summary["batch1_triggered"])
        self.assertTrue(summary["batch2_triggered"])
        self.assertEqual(summary["consolidated_profile"]["job_status"], "student")
        self.assertEqual(summary["multimodal_source_attachments"], 0)
        self.assertEqual(summary["multimodal_content_attachments"], 1)


if __name__ == "__main__":
    unittest.main()
