"""Offline model of Gemini Platform Memory Bank setup, IAM, topics, consolidation, and TTL."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


PERM_GENERATE = "aiplatform.memories.generate"
PERM_RETRIEVE = "aiplatform.memories.retrieve"

MANAGED_MEMORY_TOPICS = frozenset(
    {
        "USER_PERSONAL_INFO",
        "USER_PREFERENCES",
        "KEY_CONVERSATION_DETAILS",
        "EXPLICIT_INSTRUCTIONS",
    }
)


def parse_ttl_seconds(ttl_str: str | None) -> int | None:
    """Parse duration strings like '31536000s' into integer seconds."""
    if ttl_str is None:
        return None
    if not ttl_str.endswith("s") or not ttl_str[:-1].isdigit():
        raise ValueError(f"Invalid TTL duration format (expected '<int>s'): {ttl_str}")
    return int(ttl_str[:-1])


@dataclass(frozen=True)
class ServiceIdentity:
    """Caller identity evaluated against Memory Bank IAM permissions."""

    principal: str
    is_default_runtime_agent: bool = False
    permissions: frozenset[str] = frozenset()

    def require(self, permission: str) -> None:
        """Allow default Agent Runtime service agent or explicitly granted permissions."""
        if self.is_default_runtime_agent or permission in self.permissions:
            return
        raise PermissionError(f"{self.principal} lacks required permission: {permission}")


@dataclass(frozen=True)
class FewShotExample:
    conversation: str
    extracted_memory: str


@dataclass(frozen=True)
class MemoryBankConfig:
    """Parsed rules governing Memory Bank extraction, similarity search, TTL, and consolidation."""

    generation_model: str
    embedding_model: str
    ttl_seconds: int | None
    managed_topics: frozenset[str]
    custom_topics: frozenset[str]
    revisions_per_candidate_count: int
    generate_memories_examples: tuple[FewShotExample, ...]
    enable_third_person_memories: bool
    disable_memory_revisions: bool

    @classmethod
    def from_dict(cls, raw: dict[str, Any], project: str, location: str) -> MemoryBankConfig:
        """Normalize optional memory_bank_config dictionary with safe platform defaults."""
        raw = raw or {}
        gen_model = raw.get("generation_config", {}).get(
            "model",
            f"projects/{project}/locations/{location}/publishers/google/models/gemini-2.5-flash",
        ).format(PROJECT=project, LOCATION=location)
        emb_model = raw.get("similarity_search_config", {}).get(
            "embedding_model",
            f"projects/{project}/locations/{location}/publishers/google/models/text-embedding-005",
        ).format(PROJECT=project, LOCATION=location)
        ttl_raw = raw.get("ttl_config", {}).get("memory_revision_default_ttl")
        ttl_seconds = parse_ttl_seconds(ttl_raw)

        custom_blocks = raw.get("customization_configs") or [{}]
        block = custom_blocks[0]
        managed: set[str] = set()
        custom: set[str] = set()
        for entry in block.get("memory_topics", []):
            if "managed_memory_topic" in entry:
                topic = entry["managed_memory_topic"]
                if topic not in MANAGED_MEMORY_TOPICS:
                    raise ValueError(f"Unknown managed_memory_topic: {topic}")
                managed.add(topic)
            elif "custom_memory_topic" in entry:
                custom.add(entry["custom_memory_topic"].lower())

        if not managed and not custom:
            managed = set(MANAGED_MEMORY_TOPICS)

        rev_count = int(block.get("consolidation_config", {}).get("revisions_per_candidate_count", 1))
        if rev_count < 1:
            raise ValueError("revisions_per_candidate_count must be >= 1")

        examples = tuple(
            FewShotExample(
                conversation=ex["conversation"],
                extracted_memory=ex["extracted_memory"],
            )
            for ex in block.get("generate_memories_examples", [])
        )
        return cls(
            generation_model=gen_model,
            embedding_model=emb_model,
            ttl_seconds=ttl_seconds,
            managed_topics=frozenset(managed),
            custom_topics=frozenset(custom),
            revisions_per_candidate_count=rev_count,
            generate_memories_examples=examples,
            enable_third_person_memories=bool(block.get("enable_third_person_memories", False)),
            disable_memory_revisions=bool(raw.get("disable_memory_revisions", False)),
        )


@dataclass(frozen=True)
class MemoryRevision:
    """Single snapshot stored inside a consolidated memory candidate."""

    revision_id: str
    content: str
    topic: str
    operation: str  # ADD | UPDATE | DELETE
    created_at: float
    expires_at: float | None


@dataclass
class _MemoryCandidate:
    candidate_key: str
    revisions: list[MemoryRevision] = field(default_factory=list)

    @property
    def current(self) -> MemoryRevision | None:
        return self.revisions[-1] if self.revisions else None


@dataclass(frozen=True)
class _ApiResource:
    name: str


class MemoryBankInstance:
    """Simulated Vertex AI Memory Bank enforcing IAM, topics, revisions, consolidation, and TTL."""

    def __init__(self, resource_name: str, config: MemoryBankConfig) -> None:
        self.api_resource = _ApiResource(name=resource_name)
        self.memory_bank_id = resource_name.split("/")[-1]
        self.config = config
        self._candidates: dict[tuple[str, str], _MemoryCandidate] = {}

    def generate_memories(
        self,
        *,
        identity: ServiceIdentity,
        user_id: str,
        utterance: str,
        now: float | None = None,
    ) -> list[dict[str, Any]]:
        """Extract topic-matched facts and consolidate (ADD/UPDATE/DELETE) against revisions."""
        identity.require(PERM_GENERATE)
        ts = time.time() if now is None else now
        expires_at = (ts + self.config.ttl_seconds) if self.config.ttl_seconds is not None else None

        signals = self._extract_topic_signals(utterance)
        outcomes: list[dict[str, Any]] = []

        for candidate_key, topic, raw_fact, is_forget in signals:
            store_key = (user_id, candidate_key)
            cand = self._candidates.get(store_key)

            if is_forget:
                if cand and cand.current and cand.current.operation != "DELETE":
                    rev = MemoryRevision(
                        revision_id=f"rev-{len(cand.revisions) + 1}",
                        content="",
                        topic=topic,
                        operation="DELETE",
                        created_at=ts,
                        expires_at=expires_at,
                    )
                    self._append_revision(cand, rev)
                    outcomes.append({"candidate_key": candidate_key, "operation": "DELETE", "topic": topic})
                continue

            formatted = self._apply_perspective(raw_fact)
            if cand is None:
                cand = _MemoryCandidate(candidate_key=candidate_key)
                self._candidates[store_key] = cand
                op = "ADD"
                compared_revs = 0
            else:
                compared_revs = len(cand.revisions[-self.config.revisions_per_candidate_count :])
                op = "UPDATE"

            rev = MemoryRevision(
                revision_id=f"rev-{len(cand.revisions) + 1}",
                content=formatted,
                topic=topic,
                operation=op,
                created_at=ts,
                expires_at=expires_at,
            )
            self._append_revision(cand, rev)
            outcomes.append(
                {
                    "candidate_key": candidate_key,
                    "operation": op,
                    "topic": topic,
                    "content": formatted,
                    "compared_revisions": compared_revs,
                    "revision_count": len(cand.revisions),
                }
            )
        return outcomes

    def _append_revision(self, cand: _MemoryCandidate, rev: MemoryRevision) -> None:
        if self.config.disable_memory_revisions:
            cand.revisions = [rev]
        else:
            cand.revisions.append(rev)

    def retrieve_memories(
        self,
        *,
        identity: ServiceIdentity,
        user_id: str,
        query: str = "",
        now: float | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve active, non-deleted, non-expired memories using similarity matching."""
        identity.require(PERM_RETRIEVE)
        ts = time.time() if now is None else now
        self._purge_expired(ts)

        q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
        results: list[tuple[int, dict[str, Any]]] = []
        for (uid, key), cand in self._candidates.items():
            if uid != user_id or not cand.current or cand.current.operation == "DELETE":
                continue
            cur = cand.current
            overlap = len(q_tokens & set(re.findall(r"[a-z0-9]+", cur.content.lower()))) if q_tokens else 1
            if q_tokens and overlap == 0:
                continue
            results.append(
                (
                    overlap,
                    {
                        "candidate_key": key,
                        "content": cur.content,
                        "topic": cur.topic,
                        "revisions": len(cand.revisions),
                        "expires_at": cur.expires_at,
                    },
                )
            )
        results.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in results]

    def _purge_expired(self, ts: float) -> None:
        expired_keys = [
            key
            for key, cand in self._candidates.items()
            if cand.current and cand.current.expires_at is not None and ts >= cand.current.expires_at
        ]
        for key in expired_keys:
            del self._candidates[key]

    def _extract_topic_signals(self, text: str) -> list[tuple[str, str, str, bool]]:
        lowered = text.lower()
        extracted: list[tuple[str, str, str, bool]] = []

        # Explicit instructions (remember / forget)
        if "EXPLICIT_INSTRUCTIONS" in self.config.managed_topics:
            if "forget" in lowered and "seat" in lowered:
                extracted.append(("seat_pref", "EXPLICIT_INSTRUCTIONS", "", True))
            elif "remember:" in lowered:
                fact = text.split(":", 1)[1].strip()
                extracted.append(("explicit_note", "EXPLICIT_INSTRUCTIONS", f"prefer noting {fact}", False))

        # User preferences
        if "USER_PREFERENCES" in self.config.managed_topics and "seat" in lowered and "forget" not in lowered:
            seat = "window" if "window" in lowered else "aisle"
            extracted.append(("seat_pref", "USER_PREFERENCES", f"prefer a {seat} seat on flights", False))

        # Personal info
        if "USER_PERSONAL_INFO" in self.config.managed_topics and "my name is " in lowered:
            person = text.split("is", 1)[1].strip().rstrip(".")
            extracted.append(("user_name", "USER_PERSONAL_INFO", f"am named {person}", False))

        # Conversation details
        if "KEY_CONVERSATION_DETAILS" in self.config.managed_topics and "booked" in lowered:
            extracted.append(("booking_detail", "KEY_CONVERSATION_DETAILS", f"completed action: {text.strip()}", False))

        # Custom topics
        for custom_topic in self.config.custom_topics:
            if f"{custom_topic}:" in lowered:
                val = text.split(":", 1)[1].strip()
                extracted.append((f"custom:{custom_topic}", custom_topic, f"use {custom_topic} {val}", False))

        return extracted

    def _apply_perspective(self, verb_phrase: str) -> str:
        if self.config.enable_third_person_memories:
            if verb_phrase.startswith("am "):
                return f"User is {verb_phrase[3:]}"
            return f"User {verb_phrase}s" if verb_phrase.startswith("prefer ") else f"User {verb_phrase}"
        return f"I {verb_phrase}"


class _AgentEnginesResource:
    def create(self, *, project: str, location: str, config: dict[str, Any]) -> MemoryBankInstance:
        raw_mb = config.get("context_spec", {}).get("memory_bank_config", {})
        parsed = MemoryBankConfig.from_dict(raw_mb, project=project, location=location)
        res_name = f"projects/{project}/locations/{location}/reasoningEngines/{uuid.uuid4().hex[:8]}"
        return MemoryBankInstance(resource_name=res_name, config=parsed)


class VertexAiClient:
    """Offline stand-in for vertexai.Client(project=..., location=...)."""

    def __init__(self, project: str, location: str) -> None:
        self.project = project
        self.location = location
        self.agent_engines = _AgentEnginesClientProxy(project, location)


class _AgentEnginesClientProxy:
    def __init__(self, project: str, location: str) -> None:
        self._project = project
        self._location = location
        self._delegate = _AgentEnginesResource()

    def create(self, *, config: dict[str, Any]) -> MemoryBankInstance:
        return self._delegate.create(project=self._project, location=self._location, config=config)
