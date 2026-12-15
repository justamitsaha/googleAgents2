"""Offline demo covering ETL stages, MERGE metadata, background async ops, triggers, and cadence."""

from __future__ import annotations

import asyncio
import json

from memory_generation_pipeline import (
    AdkSession,
    CallbackContext,
    CadenceController,
    MemoryGenerationBank,
    ToolContext,
    VertexAiMemoryBankService,
)


async def run_demo() -> dict[str, object]:
    """Run all lesson memory generation patterns offline."""
    bank = MemoryGenerationBank()
    engine = "projects/cymbal-prod/locations/us-central1/reasoningEngines/re-gen1"
    scope = {"user_id": "123"}

    # 1. Non-blocking background generation + metadata MERGE
    bg_op = bank.generate(
        name=engine,
        scope=scope,
        direct_contents_source={
            "events": [
                {"content": {"role": "user", "parts": [{"text": "My favorite color is blue."}]}},
                {"content": {"role": "user", "parts": [{"text": "Nice weather today."}]}},  # noise
            ]
        },
        config={
            "wait_for_completion": False,
            "metadata": {"source_channel": {"string_value": "web_chat"}},
            "metadata_merge_strategy": "MERGE",
        },
    )
    before_flush_count = len(bank.retrieve(scope=scope))
    bank.flush_background_operations()
    after_flush = bank.retrieve(scope=scope)

    # 2. Direct extracted fact via agent (direct_memories_source) merges additional metadata
    bank.generate(
        name=engine,
        scope=scope,
        direct_memories_source={"direct_memories": [{"fact": "Prefers concise Markdown tables."}]},
        config={
            "metadata": {"verified": {"bool_value": True}},
            "metadata_merge_strategy": "MERGE",
        },
    )

    # 3. Streaming IngestEvents with event_count=2 & event_id deduplication + 24h failsafe
    stream_res1 = bank.ingest_events(
        name=engine,
        stream_id="my-custom-stream",
        direct_contents_source={
            "events": [
                {"event_id": "e1", "content": {"role": "user", "parts": [{"text": "I prefer window seat."}]}},
                {"event_id": "e1", "content": {"role": "user", "parts": [{"text": "Duplicate e1"}]}},
            ]
        },
        generation_trigger_config={"generation_rule": {"event_count": 2}},
        scope=scope,
        now=1000.0,
    )
    failsafe_res = bank.check_stream_timers(
        name=engine,
        stream_id="my-custom-stream",
        scope=scope,
        generation_trigger_config={"generation_rule": {"event_count": 10}},
        now=1000.0 + 86400.0,
    )

    # 4. ADK CallbackContext + ToolContext
    adk_svc = VertexAiMemoryBankService(engine, bank)
    adk_sess = AdkSession(
        app_name="partner_app",
        user_id="u99",
        events=[{"content": {"role": "user", "parts": [{"text": "Our project stack is ADK + Vertex AI."}]}}],
    )
    await CallbackContext(adk_sess, adk_svc).add_session_to_memory()
    adk_hits = await ToolContext("partner_app", "u99", adk_svc).search_memory("ADK")

    # 5. Cadence controller (processes delta turns every 2 turns)
    cadence_sess = AdkSession(app_name="cadence_app", user_id="u7")
    cadence_ctrl = CadenceController(cadence_turns=2, bank=bank, engine_name=engine)
    turn_triggers = []
    for idx in range(1, 5):
        cadence_sess.events.append({"content": {"role": "user", "parts": [{"text": f"Turn {idx}"}]}})
        turn_triggers.append(cadence_ctrl.maybe_generate(cadence_sess, idx))

    return {
        "bg_before_flush_count": before_flush_count,
        "bg_done_after_flush": bg_op.done,
        "after_flush_facts": [m.fact for m in after_flush],
        "stream1_buffered": stream_res1["buffered_events"],
        "deduplicated_skips": bank.stats.deduplicated_skips,
        "failsafe_24h_reason": failsafe_res["reason"],
        "adk_retrieved": [h.fact for h in adk_hits],
        "cadence_turn_triggers": turn_triggers,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_demo()), indent=2))
