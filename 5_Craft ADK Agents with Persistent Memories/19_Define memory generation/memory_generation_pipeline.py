"""Offline model of the 4-stage Memory Generation ETL, IngestEvents rules, and ADK callbacks."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


TWENTY_FOUR_HOURS_SEC = 24 * 60 * 60


@dataclass(frozen=True)
class ConsolidatedMemory:
    """Durable memory record produced by Stage 3 & Stage 4."""

    memory_id: str
    fact: str
    topic: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BackgroundOperation:
    """Handle returned when GenerateMemories executes with wait_for_completion=False."""

    operation_id: str
    done: bool = False
    result: dict[str, Any] | None = None


@dataclass
class _StreamState:
    first_ingested_at: float
    last_ingested_at: float
    last_poll_at: float
    events: list[dict[str, Any]] = field(default_factory=list)
    seen_event_ids: set[str] = field(default_factory=set)


@dataclass
class PipelineStats:
    """Tracks extraction vs consolidation calls to compare trigger strategies."""

    extraction_llm_calls: int = 0
    consolidation_llm_calls: int = 0
    events_processed: int = 0
    deduplicated_skips: int = 0


class MemoryGenerationBank:
    """Models GenerateMemories (sync/async) + IngestEvents stream triggers + 4-stage ETL."""

    def __init__(self) -> None:
        self.stats = PipelineStats()
        # scoped storage keyed by canonical scope tuple
        self._memories: dict[tuple[tuple[str, str], ...], dict[str, ConsolidatedMemory]] = {}
        self._streams: dict[tuple[str, tuple[tuple[str, str], ...]], _StreamState] = {}
        self._pending_jobs: list[tuple[BackgroundOperation, dict[str, Any]]] = []

    @staticmethod
    def _norm_scope(scope: dict[str, str]) -> tuple[tuple[str, str], ...]:
        if not scope or "user_id" not in scope:
            raise ValueError("scope must include user_id")
        return tuple(sorted((k, str(v)) for k, v in scope.items()))

    def generate(
        self,
        *,
        name: str,
        scope: dict[str, str],
        direct_contents_source: dict[str, Any] | None = None,
        direct_memories_source: dict[str, Any] | None = None,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any] | BackgroundOperation:
        """Execute GenerateMemories immediately or defer as a background operation."""
        cfg = dict(config or {})
        payload = {
            "name": name,
            "scope": dict(scope),
            "direct_contents_source": direct_contents_source,
            "direct_memories_source": direct_memories_source,
            "config": cfg,
        }
        if cfg.get("wait_for_completion", True) is False:
            op = BackgroundOperation(operation_id=f"op-{uuid.uuid4().hex[:8]}", done=False)
            self._pending_jobs.append((op, payload))
            return op
        return self._run_etl(**payload)

    def flush_background_operations(self) -> list[BackgroundOperation]:
        """Run all queued wait_for_completion=False jobs."""
        completed: list[BackgroundOperation] = []
        while self._pending_jobs:
            op, payload = self._pending_jobs.pop(0)
            op.result = self._run_etl(**payload)
            op.done = True
            completed.append(op)
        return completed

    def _run_etl(
        self,
        *,
        name: str,
        scope: dict[str, str],
        direct_contents_source: dict[str, Any] | None,
        direct_memories_source: dict[str, Any] | None,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        del name  # validated resource name in caller path
        norm_scope = self._norm_scope(scope)
        store = self._memories.setdefault(norm_scope, {})

        candidates: list[tuple[str, str, str]] = []
        if direct_contents_source:
            events = direct_contents_source.get("events", [])
            self.stats.events_processed += len(events)
            # Stage 2: Extraction & topic filtering via LLM
            self.stats.extraction_llm_calls += 1
            for evt in events:
                text = " ".join(
                    p.get("text", "") for p in evt.get("content", {}).get("parts", [])
                ).strip()
                candidates.extend(self._extract_topic_facts(text))

        if direct_memories_source:
            # Agent already extracted the fact -> skip extraction LLM and jump straight to Stage 3
            for item in direct_memories_source.get("direct_memories", []):
                fact = item.get("fact", "").strip()
                if fact:
                    candidates.append((f"direct:{fact.lower()[:24]}", "explicit_direct", fact))

        # Stage 3 & 4: Consolidation ("self-edit") + Storage + metadata merge
        incoming_meta = dict(config.get("metadata", {}))
        merge_strategy = config.get("metadata_merge_strategy", "REPLACE")
        updated_records: list[ConsolidatedMemory] = []

        if candidates:
            self.stats.consolidation_llm_calls += 1

        for cand_key, topic, fact_text in candidates:
            existing = store.get(cand_key)
            merged_meta = dict(existing.metadata) if (existing and merge_strategy == "MERGE") else {}
            merged_meta.update(incoming_meta)

            rec = ConsolidatedMemory(
                memory_id=existing.memory_id if existing else f"mem-{uuid.uuid4().hex[:8]}",
                fact=fact_text,
                topic=topic,
                metadata=merged_meta,
            )
            store[cand_key] = rec
            updated_records.append(rec)

        return {"consolidated_count": len(updated_records), "memories": updated_records}

    @staticmethod
    def _extract_topic_facts(text: str) -> list[tuple[str, str, str]]:
        lowered = text.lower()
        results: list[tuple[str, str, str]] = []
        if "favorite color is " in lowered:
            color = text.split("is", 1)[1].strip().rstrip(".")
            results.append(("pref:favorite_color", "USER_PREFERENCES", f"Favorite color is {color}."))
        elif "prefer " in lowered and "seat" in lowered:
            seat = "window" if "window" in lowered else "aisle"
            results.append(("pref:seat", "USER_PREFERENCES", f"Prefers {seat} seat."))
        elif "project stack is " in lowered:
            stack = text.split("is", 1)[1].strip().rstrip(".")
            results.append(("detail:stack", "KEY_CONVERSATION_DETAILS", f"Project stack is {stack}."))
        return results

    def ingest_events(
        self,
        *,
        name: str,
        stream_id: str,
        direct_contents_source: dict[str, Any],
        generation_trigger_config: dict[str, Any],
        scope: dict[str, str],
        now: float | None = None,
    ) -> dict[str, Any]:
        """Buffer events with event_id dedup and fire generation on rule match."""
        ts = time.time() if now is None else now
        norm_scope = self._norm_scope(scope)
        rule = generation_trigger_config.get("generation_rule", {})
        self._validate_trigger_rule(rule)

        stream_key = (stream_id, norm_scope)
        stream = self._streams.get(stream_key)
        if stream is None:
            stream = _StreamState(first_ingested_at=ts, last_ingested_at=ts, last_poll_at=ts)
            self._streams[stream_key] = stream

        added = 0
        for evt in direct_contents_source.get("events", []):
            evt_id = evt.get("event_id")
            if evt_id is not None:
                if str(evt_id) in stream.seen_event_ids:
                    self.stats.deduplicated_skips += 1
                    continue
                stream.seen_event_ids.add(str(evt_id))
            stream.events.append(evt)
            stream.last_ingested_at = ts
            added += 1

        flushed = False
        generated_count = 0
        force_flush = bool(rule.get("force_flush", False))
        event_limit = rule.get("event_count")
        should_flush = force_flush or (event_limit is not None and len(stream.events) >= int(event_limit))

        if should_flush and stream.events:
            res = self._flush_stream(name=name, scope=scope, stream=stream, now=ts)
            flushed = True
            generated_count = res["consolidated_count"]

        return {
            "accepted_events": added,
            "buffered_events": len(stream.events),
            "flushed": flushed,
            "generated_count": generated_count,
        }

    def check_stream_timers(
        self,
        *,
        name: str,
        stream_id: str,
        scope: dict[str, str],
        generation_trigger_config: dict[str, Any],
        now: float,
    ) -> dict[str, Any]:
        """Evaluate idle_duration, fixed_interval, and 24-hour safety auto-flush."""
        rule = generation_trigger_config.get("generation_rule", {})
        self._validate_trigger_rule(rule)
        norm_scope = self._norm_scope(scope)
        stream = self._streams.get((stream_id, norm_scope))
        if stream is None or not stream.events:
            return {"flushed": False, "reason": "empty", "generated_count": 0}

        idle_sec = rule.get("idle_duration")
        fixed_sec = rule.get("fixed_interval")

        reason = None
        if (now - stream.first_ingested_at) >= TWENTY_FOUR_HOURS_SEC:
            reason = "auto_flush_24h"
        elif idle_sec is not None and (now - stream.last_ingested_at) >= int(idle_sec):
            reason = "idle_duration"
        elif fixed_sec is not None and (now - stream.last_poll_at) >= int(fixed_sec):
            reason = "fixed_interval"

        if reason is None:
            return {"flushed": False, "reason": "pending", "generated_count": 0}

        res = self._flush_stream(name=name, scope=scope, stream=stream, now=now)
        return {"flushed": True, "reason": reason, "generated_count": res["consolidated_count"]}

    def _flush_stream(self, *, name: str, scope: dict[str, str], stream: _StreamState, now: float) -> dict[str, Any]:
        batch = list(stream.events)
        stream.events.clear()
        stream.first_ingested_at = now
        stream.last_poll_at = now
        return self._run_etl(
            name=name,
            scope=scope,
            direct_contents_source={"events": batch},
            direct_memories_source=None,
            config={},
        )

    @staticmethod
    def _validate_trigger_rule(rule: dict[str, Any]) -> None:
        for field_name in ("idle_duration", "fixed_interval"):
            if field_name in rule and rule[field_name] is not None:
                val = int(rule[field_name])
                if val <= 0 or val % 60 != 0:
                    raise ValueError(f"{field_name} must be a positive multiple of 60 seconds")

    def retrieve(self, *, scope: dict[str, str], query: str = "") -> list[ConsolidatedMemory]:
        """Search consolidated durable memories for scope."""
        norm_scope = self._norm_scope(scope)
        records = list(self._memories.get(norm_scope, {}).values())
        if not query.strip():
            return records
        q_toks = set(re.findall(r"[a-z0-9]+", query.lower()))
        return [r for r in records if q_toks & set(re.findall(r"[a-z0-9]+", r.fact.lower()))]


@dataclass
class AdkSession:
    app_name: str
    user_id: str
    events: list[dict[str, Any]] = field(default_factory=list)


class VertexAiMemoryBankService:
    """ADK BaseMemoryService wrapper calling MemoryGenerationBank."""

    def __init__(self, engine_name: str, bank: MemoryGenerationBank) -> None:
        self.engine_name = engine_name
        self.bank = bank

    async def add_session_to_memory(self, session: AdkSession) -> dict[str, Any] | BackgroundOperation:
        """Trigger GenerateMemories over all events in session."""
        return self.bank.generate(
            name=self.engine_name,
            scope={"user_id": session.user_id, "app_name": session.app_name},
            direct_contents_source={"events": list(session.events)},
        )

    async def search_memory(self, *, app_name: str, user_id: str, query: str) -> list[ConsolidatedMemory]:
        """Trigger RetrieveMemories scoped to (app_name, user_id)."""
        return self.bank.retrieve(scope={"user_id": user_id, "app_name": app_name}, query=query)


class CallbackContext:
    """Models callback_context.add_session_to_memory()."""

    def __init__(self, session: AdkSession, memory_service: VertexAiMemoryBankService) -> None:
        self.session = session
        self.memory_service = memory_service

    async def add_session_to_memory(self) -> None:
        await self.memory_service.add_session_to_memory(self.session)


class ToolContext:
    """Models tool_context.search_memory() used by LoadMemoryTool / PreloadMemoryTool."""

    def __init__(self, app_name: str, user_id: str, memory_service: VertexAiMemoryBankService) -> None:
        self.app_name = app_name
        self.user_id = user_id
        self.memory_service = memory_service

    async def search_memory(self, query: str) -> list[ConsolidatedMemory]:
        return await self.memory_service.search_memory(
            app_name=self.app_name,
            user_id=self.user_id,
            query=query,
        )


class CadenceController:
    """Demonstrates turn-cadence checkpointing so processed turns aren't re-extracted."""

    def __init__(self, cadence_turns: int, bank: MemoryGenerationBank, engine_name: str) -> None:
        if cadence_turns < 1:
            raise ValueError("cadence_turns must be >= 1")
        self.cadence_turns = cadence_turns
        self.bank = bank
        self.engine_name = engine_name
        self._cursor = 0

    def maybe_generate(self, session: AdkSession, turn_number: int) -> bool:
        """Process ONLY delta events when turn_number hits cadence_turns boundary."""
        if turn_number % self.cadence_turns != 0:
            return False
        delta = session.events[self._cursor :]
        if not delta:
            return False
        self.bank.generate(
            name=self.engine_name,
            scope={"user_id": session.user_id, "app_name": session.app_name},
            direct_contents_source={"events": delta},
        )
        self._cursor = len(session.events)
        return True
