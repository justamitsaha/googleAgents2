"""Offline model of LLM-driven memory consolidation, metadata strategies, and allowed_topics."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any


VALID_MERGE_STRATEGIES = frozenset({"MERGE", "OVERWRITE", "REQUIRE_EXACT_MATCH"})


@dataclass(frozen=True)
class ConsolidatedRecord:
    """Persisted memory entry with semantic key, content, typed metadata, and TTL."""

    memory_id: str
    user_id: str
    semantic_key: str
    topic: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = 0.0
    updated_at: float = 0.0
    expires_at: float | None = None


@dataclass(frozen=True)
class TransactionLogEntry:
    """Provenance audit record emitted by Step 3 (Execute transaction)."""

    operation: str  # ADD | UPDATE | DELETE | PRUNE_TTL
    memory_id: str
    semantic_key: str
    reason: str
    previous_content: str | None
    new_content: str | None
    timestamp: float


def _normalize_metadata(meta: dict[str, Any] | None) -> dict[str, Any]:
    return dict(meta or {})


def _merge_metadata(existing: dict[str, Any], incoming: dict[str, Any], strategy: str) -> dict[str, Any]:
    if strategy == "MERGE":
        combined = dict(existing)
        combined.update(incoming)
        return combined
    if strategy == "OVERWRITE":
        return dict(incoming)
    if strategy == "REQUIRE_EXACT_MATCH":
        # Checked before merge; exact match leaves metadata identical
        return dict(incoming)
    raise ValueError(f"Unsupported metadata_merge_strategy: {strategy}")


class ConsolidationEngine:
    """Models 3-step consolidation workflow: candidate retrieval -> LLM analysis -> transaction."""

    _ALL_MANAGED_TOPICS = frozenset(
        {"USER_PERSONAL_INFO", "USER_PREFERENCES", "KEY_CONVERSATION_DETAILS", "EXPLICIT_INSTRUCTIONS"}
    )

    def __init__(self, default_ttl_seconds: float | None = None) -> None:
        self.default_ttl_seconds = default_ttl_seconds
        self._store: dict[str, ConsolidatedRecord] = {}
        self.transaction_log: list[TransactionLogEntry] = []

    def generate(
        self,
        *,
        user_id: str,
        utterance: str,
        config: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> list[TransactionLogEntry]:
        """Run allowed_topics extraction followed by the 3-step consolidation transaction."""
        cfg = dict(config or {})
        ts = time.time() if now is None else now
        strategy = cfg.get("metadata_merge_strategy", "MERGE")
        if strategy not in VALID_MERGE_STRATEGIES:
            raise ValueError(f"Unsupported metadata_merge_strategy: {strategy}")

        incoming_meta = _normalize_metadata(cfg.get("metadata"))
        ttl_override = cfg.get("ttl_seconds", self.default_ttl_seconds)
        expires_at = (ts + float(ttl_override)) if ttl_override is not None else None

        # Step 1a: Prune expired entries (relevance decay)
        self._prune_expired(user_id=user_id, now=ts)

        # Restrict topics per request if allowed_topics is provided
        allowed_managed, allowed_custom = self._resolve_allowed_topics(cfg.get("allowed_topics"))
        insights = self._extract_insights(utterance, allowed_managed, allowed_custom)

        emitted: list[TransactionLogEntry] = []
        for semantic_key, topic, new_content, change_reason in insights:
            # Step 1b: Retrieval and candidate selection
            candidates = self._select_candidates(user_id=user_id, semantic_key=semantic_key)

            if strategy == "REQUIRE_EXACT_MATCH":
                candidates = [c for c in candidates if c.metadata == incoming_meta]

            # Step 2 & 3: Analyze conflict/dedup/evolution and commit transaction
            if change_reason == "invalidate":
                for cand in candidates:
                    del self._store[cand.memory_id]
                    tx = TransactionLogEntry(
                        operation="DELETE",
                        memory_id=cand.memory_id,
                        semantic_key=semantic_key,
                        reason="contradiction_or_forget",
                        previous_content=cand.content,
                        new_content=None,
                        timestamp=ts,
                    )
                    self.transaction_log.append(tx)
                    emitted.append(tx)
                continue

            if candidates:
                target = candidates[0]
                next_meta = _merge_metadata(target.metadata, incoming_meta, strategy)
                updated = ConsolidatedRecord(
                    memory_id=target.memory_id,
                    user_id=user_id,
                    semantic_key=semantic_key,
                    topic=topic,
                    content=new_content,
                    metadata=next_meta,
                    created_at=target.created_at,
                    updated_at=ts,
                    expires_at=expires_at,
                )
                self._store[target.memory_id] = updated
                tx = TransactionLogEntry(
                    operation="UPDATE",
                    memory_id=target.memory_id,
                    semantic_key=semantic_key,
                    reason=change_reason,
                    previous_content=target.content,
                    new_content=new_content,
                    timestamp=ts,
                )
                self.transaction_log.append(tx)
                emitted.append(tx)
            else:
                mem_id = f"mem-{uuid.uuid4().hex[:8]}"
                created = ConsolidatedRecord(
                    memory_id=mem_id,
                    user_id=user_id,
                    semantic_key=semantic_key,
                    topic=topic,
                    content=new_content,
                    metadata=incoming_meta,
                    created_at=ts,
                    updated_at=ts,
                    expires_at=expires_at,
                )
                self._store[mem_id] = created
                tx = TransactionLogEntry(
                    operation="ADD",
                    memory_id=mem_id,
                    semantic_key=semantic_key,
                    reason=change_reason,
                    previous_content=None,
                    new_content=new_content,
                    timestamp=ts,
                )
                self.transaction_log.append(tx)
                emitted.append(tx)

        return emitted

    def retrieve_active(self, *, user_id: str, now: float | None = None) -> list[ConsolidatedRecord]:
        """Return all non-expired consolidated records for user_id."""
        ts = time.time() if now is None else now
        self._prune_expired(user_id=user_id, now=ts)
        return [rec for rec in self._store.values() if rec.user_id == user_id]

    def _select_candidates(self, *, user_id: str, semantic_key: str) -> list[ConsolidatedRecord]:
        return [
            rec
            for rec in self._store.values()
            if rec.user_id == user_id and rec.semantic_key == semantic_key
        ]

    def _prune_expired(self, *, user_id: str, now: float) -> None:
        expired = [
            rec
            for rec in self._store.values()
            if rec.user_id == user_id and rec.expires_at is not None and now >= rec.expires_at
        ]
        for rec in expired:
            del self._store[rec.memory_id]
            self.transaction_log.append(
                TransactionLogEntry(
                    operation="PRUNE_TTL",
                    memory_id=rec.memory_id,
                    semantic_key=rec.semantic_key,
                    reason="relevance_decay_ttl",
                    previous_content=rec.content,
                    new_content=None,
                    timestamp=now,
                )
            )

    def _resolve_allowed_topics(self, allowed_topics: list[dict[str, str]] | None) -> tuple[set[str], set[str] | None]:
        if allowed_topics is None:
            return set(self._ALL_MANAGED_TOPICS), None  # None means all custom labels permitted
        managed: set[str] = set()
        custom: set[str] = set()
        for entry in allowed_topics:
            if "managed_memory_topic" in entry:
                managed.add(entry["managed_memory_topic"])
            if "custom_memory_topic_label" in entry:
                custom.add(entry["custom_memory_topic_label"].lower())
        return managed, custom

    @staticmethod
    def _extract_insights(
        text: str,
        allowed_managed: set[str],
        allowed_custom: set[str] | None,
    ) -> list[tuple[str, str, str, str]]:
        lowered = text.lower()
        found: list[tuple[str, str, str, str]] = []

        # Travel NYC / New York deduplication -> same canonical semantic_key
        if "KEY_CONVERSATION_DETAILS" in allowed_managed and ("nyc" in lowered or "new york" in lowered):
            found.append(
                (
                    "travel:nyc",
                    "KEY_CONVERSATION_DETAILS",
                    "Planning travel to New York City (NYC).",
                    "dedup_or_new",
                )
            )

        # Marketing evolution / interest
        if "USER_PERSONAL_INFO" in allowed_managed and "marketing" in lowered:
            if "q4" in lowered or "leading" in lowered:
                found.append(
                    (
                        "role:marketing",
                        "USER_PERSONAL_INFO",
                        "Leading Q4 marketing launch project.",
                        "evolution",
                    )
                )
            else:
                found.append(
                    (
                        "role:marketing",
                        "USER_PERSONAL_INFO",
                        "Interested in marketing.",
                        "new_interest",
                    )
                )

        # Conflicting seat preference / invalidation
        if "USER_PREFERENCES" in allowed_managed and "seat" in lowered:
            if "cancel" in lowered or "forget" in lowered:
                found.append(("pref:seat", "USER_PREFERENCES", "", "invalidate"))
            else:
                seat = "window" if "window" in lowered else "aisle"
                found.append(
                    ("pref:seat", "USER_PREFERENCES", f"Prefers {seat} seat.", "conflict_resolution")
                )

        # Personal name
        if "USER_PERSONAL_INFO" in allowed_managed and "name is " in lowered:
            person = text.split("is", 1)[1].strip().rstrip(".")
            found.append(("user:name", "USER_PERSONAL_INFO", f"User's name is {person}.", "identity"))

        # Custom business_feedback
        if (allowed_custom is None or "business_feedback" in allowed_custom) and "feedback:" in lowered:
            fb = text.split(":", 1)[1].strip()
            found.append(("custom:business_feedback", "business_feedback", fb, "custom_topic"))

        return found
