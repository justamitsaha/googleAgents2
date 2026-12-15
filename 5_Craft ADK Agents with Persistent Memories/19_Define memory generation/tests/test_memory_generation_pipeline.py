"""Unit tests mapped 1-to-1 to specs/memory-generation-pipeline.md Gherkin scenarios."""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_generation_demo import run_demo  # noqa: E402
from memory_generation_pipeline import (  # noqa: E402
    TWENTY_FOUR_HOURS_SEC,
    AdkSession,
    CallbackContext,
    CadenceController,
    MemoryGenerationBank,
    ToolContext,
    VertexAiMemoryBankService,
)


class MemoryGenerationTests(unittest.IsolatedAsyncioTestCase):
    """Offline tests covering ETL stages, async execution, triggers, ADK tools, and cadence."""

    def test_scenario_etl_filters_noise_and_merges_metadata(self) -> None:
        bank = MemoryGenerationBank()
        engine = "projects/p/locations/l/reasoningEngines/re-1"
        scope = {"user_id": "123"}

        # direct_contents_source filters off-topic utterance & invokes extraction LLM
        bank.generate(
            name=engine,
            scope=scope,
            direct_contents_source={
                "events": [
                    {"content": {"role": "user", "parts": [{"text": "My favorite color is blue."}]}},
                    {"content": {"role": "user", "parts": [{"text": "Just saying hi!"}]}},
                ]
            },
            config={
                "metadata": {"source": {"string_value": "chat"}},
                "metadata_merge_strategy": "MERGE",
            },
        )
        self.assertEqual(bank.stats.extraction_llm_calls, 1)
        mems = bank.retrieve(scope=scope)
        self.assertEqual([m.fact for m in mems], ["Favorite color is blue."])

        # direct_memories_source bypasses extraction LLM & MERGE preserves old + adds new metadata
        ts_val = datetime.datetime(2027, 1, 1, 12, 30, 0, tzinfo=datetime.timezone.utc).isoformat()
        bank.generate(
            name=engine,
            scope=scope,
            direct_memories_source={"direct_memories": [{"fact": "User prefers concise bullets."}]},
            config={
                "metadata": {"my_timestamp_key": {"timestamp_value": ts_val}},
                "metadata_merge_strategy": "MERGE",
            },
        )
        # Send another metadata key for exact same direct_memories key -> must keep both keys
        bank.generate(
            name=engine,
            scope=scope,
            direct_memories_source={"direct_memories": [{"fact": "User prefers concise bullets."}]},
            config={
                "metadata": {"my_boolean_key": {"bool_value": True}},
                "metadata_merge_strategy": "MERGE",
            },
        )
        self.assertEqual(bank.stats.extraction_llm_calls, 1)  # unchanged!
        concise_rec = bank.retrieve(scope=scope, query="concise")[0]
        self.assertIn("my_timestamp_key", concise_rec.metadata)
        self.assertIn("my_boolean_key", concise_rec.metadata)

    def test_scenario_background_wait_for_completion_false(self) -> None:
        bank = MemoryGenerationBank()
        op = bank.generate(
            name="re-bg",
            scope={"user_id": "123"},
            direct_contents_source={
                "events": [{"content": {"role": "user", "parts": [{"text": "My favorite color is green."}]}}]
            },
            config={"wait_for_completion": False},
        )
        self.assertFalse(op.done)
        self.assertEqual(bank.retrieve(scope={"user_id": "123"}), [])

        bank.flush_background_operations()
        self.assertTrue(op.done)
        self.assertEqual(bank.retrieve(scope={"user_id": "123"})[0].fact, "Favorite color is green.")

    def test_scenario_ingest_events_triggers_dedup_and_multiples_of_60(self) -> None:
        bank = MemoryGenerationBank()
        scope = {"user_id": "123"}

        # Non-multiple of 60 rejected for idle_duration / fixed_interval
        with self.assertRaises(ValueError):
            bank.ingest_events(
                name="re-1",
                stream_id="bad",
                direct_contents_source={"events": []},
                generation_trigger_config={"generation_rule": {"idle_duration": 45}},
                scope=scope,
            )

        # event_count=3 + deduplication of duplicate event-1
        r1 = bank.ingest_events(
            name="re-1",
            stream_id="s-1",
            direct_contents_source={
                "events": [
                    {"event_id": "e1", "content": {"role": "user", "parts": [{"text": "My favorite color is red."}]}},
                    {"event_id": "e1", "content": {"role": "user", "parts": [{"text": "My favorite color is red."}]}},
                    {"event_id": "e2", "content": {"role": "user", "parts": [{"text": "I prefer window seat."}]}},
                ]
            },
            generation_trigger_config={"generation_rule": {"event_count": 3}},
            scope=scope,
            now=100.0,
        )
        self.assertFalse(r1["flushed"])
        self.assertEqual(r1["buffered_events"], 2)
        self.assertEqual(bank.stats.deduplicated_skips, 1)

        # Third unique event triggers flush
        r2 = bank.ingest_events(
            name="re-1",
            stream_id="s-1",
            direct_contents_source={
                "events": [
                    {"event_id": "e3", "content": {"role": "user", "parts": [{"text": "Our project stack is ADK."}]}}
                ]
            },
            generation_trigger_config={"generation_rule": {"event_count": 3}},
            scope=scope,
            now=110.0,
        )
        self.assertTrue(r2["flushed"])
        self.assertEqual(r2["generated_count"], 3)

        # Idle duration / 24h auto-flush test
        bank.ingest_events(
            name="re-1",
            stream_id="s-2",
            direct_contents_source={
                "events": [{"event_id": "e9", "content": {"role": "user", "parts": [{"text": "I prefer aisle seat."}]}}]
            },
            generation_trigger_config={"generation_rule": {"event_count": 10}},
            scope=scope,
            now=500.0,
        )
        failsafe = bank.check_stream_timers(
            name="re-1",
            stream_id="s-2",
            scope=scope,
            generation_trigger_config={"generation_rule": {"idle_duration": 120}},
            now=500.0 + TWENTY_FOUR_HOURS_SEC,
        )
        self.assertTrue(failsafe["flushed"])
        self.assertEqual(failsafe["reason"], "auto_flush_24h")

    async def test_scenario_adk_callback_and_tool_context_integration(self) -> None:
        bank = MemoryGenerationBank()
        svc = VertexAiMemoryBankService("re-adk", bank)
        sess = AdkSession(
            app_name="adk_app",
            user_id="u42",
            events=[{"content": {"role": "user", "parts": [{"text": "My favorite color is teal."}]}}],
        )
        await CallbackContext(sess, svc).add_session_to_memory()
        found = await ToolContext("adk_app", "u42", svc).search_memory("teal")
        self.assertEqual([m.fact for m in found], ["Favorite color is teal."])

    def test_scenario_cadence_controller_processes_delta_without_reprocessing(self) -> None:
        bank = MemoryGenerationBank()
        sess = AdkSession(app_name="cad_app", user_id="u1")
        ctrl = CadenceController(cadence_turns=2, bank=bank, engine_name="re-cad")

        for turn in range(1, 5):
            sess.events.append({"content": {"role": "user", "parts": [{"text": f"Turn {turn}"}]}})
            ctrl.maybe_generate(sess, turn)

        # 4 total turns recorded, 2 cadence triggers -> strictly 4 events processed once each
        self.assertEqual(bank.stats.extraction_llm_calls, 2)
        self.assertEqual(bank.stats.events_processed, 4)

    async def test_demo_runs_cleanly(self) -> None:
        summary = await run_demo()
        self.assertEqual(summary["bg_before_flush_count"], 0)
        self.assertTrue(summary["bg_done_after_flush"])
        self.assertEqual(summary["after_flush_facts"], ["Favorite color is blue."])
        self.assertEqual(summary["deduplicated_skips"], 1)
        self.assertEqual(summary["failsafe_24h_reason"], "auto_flush_24h")
        self.assertEqual(summary["cadence_turn_triggers"], [False, True, False, True])


if __name__ == "__main__":
    unittest.main()
