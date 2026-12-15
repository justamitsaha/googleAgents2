"""Offline models of ADK MemoryServices, Collaborative Memory Stack, and Memory vs RAG."""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP_WORDS = frozenset({"a", "an", "and", "are", "do", "for", "i", "in", "is", "my", "of", "on", "the", "to", "what"})

_SEMANTIC_SYNONYMS: dict[str, set[str]] = {
    "airplane": {"flight", "plane", "seat", "travel", "cabin", "boarding"},
    "seat": {"seating", "window", "aisle", "flight", "airplane"},
    "preference": {"prefer", "favorite", "like", "seat"},
    "baggage": {"luggage", "carryon", "bag", "allowance"},
    "return": {"refund", "exchange", "policy"},
}


def _tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOP_WORDS}


def _expand_semantics(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    for tok in tokens:
        expanded.update(_SEMANTIC_SYNONYMS.get(tok, set()))
    return expanded


@dataclass(frozen=True)
class SessionTurn:
    """Single conversational turn or tool observation stored in Sessions."""

    author: str
    content: str
    tool_used: str | None = None
    succeeded: bool = True


@dataclass
class ConversationSession:
    """Raw session container feeding the Memory Manager."""

    app_name: str
    user_id: str
    session_id: str
    turns: list[SessionTurn] = field(default_factory=list)


@dataclass(frozen=True)
class MemoryHit:
    """Framework-agnostic memory search result returned by MemoryService."""

    content: str
    kind: str  # raw_turn | user_fact | procedural_playbook | rag_transcript
    topic: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_framework_agnostic_dict(self) -> dict[str, Any]:
        """Serialize into plain strings/dicts sharable across ADK, LangGraph, etc."""
        return {"content": self.content, "kind": self.kind, "topic": self.topic, "score": self.score}


class MemoryService(ABC):
    """Unified ADK MemoryService contract."""

    @abstractmethod
    def add_session_to_memory(self, session: ConversationSession) -> int:
        """Ingest a session into memory storage and return count of records stored."""

    @abstractmethod
    def search_memory(self, app_name: str, user_id: str, query: str, top_k: int = 5) -> list[MemoryHit]:
        """Search persisted memories relevant to query."""


class InMemoryMemoryService(MemoryService):
    """Dev/prototyping memory: stores full raw turns in RAM and runs basic keyword matching."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, str], list[str]] = {}

    def add_session_to_memory(self, session: ConversationSession) -> int:
        bucket = self._records.setdefault((session.app_name, session.user_id), [])
        added = 0
        for turn in session.turns:
            entry = f"{turn.author}: {turn.content}"
            bucket.append(entry)
            added += 1
        return added

    def search_memory(self, app_name: str, user_id: str, query: str, top_k: int = 5) -> list[MemoryHit]:
        q_tokens = _tokens(query)
        entries = self._records.get((app_name, user_id), [])
        hits: list[MemoryHit] = []
        for entry in entries:
            overlap = len(q_tokens & _tokens(entry))
            if overlap > 0:
                hits.append(MemoryHit(content=entry, kind="raw_turn", topic="raw", score=float(overlap)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]


class VertexAiMemoryBankService(MemoryService):
    """Active managed memory service: LLM-style extraction, consolidation, and semantic search."""

    def __init__(self, project_id: str = "cymbal-prod", runtime_id: str = "rt-memory-01") -> None:
        self.project_id = project_id
        self.runtime_id = runtime_id
        # Consolidated user memories keyed by (app_name, user_id, fact_key)
        self._consolidated: dict[tuple[str, str], dict[str, MemoryHit]] = {}

    def add_session_to_memory(self, session: ConversationSession) -> int:
        bucket = self._consolidated.setdefault((session.app_name, session.user_id), {})
        stored_count = 0
        for turn in session.turns:
            if turn.tool_used and turn.succeeded:
                key = f"procedural:{turn.tool_used}"
                bucket[key] = MemoryHit(
                    content=f"Successful strategy: use tool '{turn.tool_used}' for similar requests.",
                    kind="procedural_playbook",
                    topic="procedural",
                    score=1.0,
                )
                stored_count += 1

            for fact_key, fact_text, topic in self._extract_facts(turn.content):
                bucket[fact_key] = MemoryHit(
                    content=fact_text,
                    kind="user_fact",
                    topic=topic,
                    score=1.0,
                )
                stored_count += 1
        return stored_count

    @staticmethod
    def _extract_facts(text: str) -> list[tuple[str, str, str]]:
        lowered = text.lower()
        facts: list[tuple[str, str, str]] = []
        if "seat" in lowered and ("window" in lowered or "aisle" in lowered):
            pref = "window" if "window" in lowered else "aisle"
            facts.append(("pref:airplane_seat", f"User prefers {pref} seat on airplanes.", "travel_seat"))
        if "favorite team" in lowered:
            team = text.split("is")[-1].strip().rstrip(".")
            facts.append(("pref:favorite_team", f"User's favorite sports team is {team}.", "sports_team"))
        if "return policy" in lowered:
            facts.append(("intent:return_policy", "User asked about product return policy.", "return_policy"))
        return facts

    def search_memory(self, app_name: str, user_id: str, query: str, top_k: int = 5) -> list[MemoryHit]:
        q_sem = _expand_semantics(_tokens(query))
        hits: list[MemoryHit] = []
        for record in self._consolidated.get((app_name, user_id), {}).values():
            r_sem = _expand_semantics(_tokens(record.content))
            overlap = len(q_sem & r_sem)
            if overlap > 0:
                score = round(overlap / max(1, math.sqrt(len(q_sem) * len(r_sem))), 4)
                hits.append(MemoryHit(content=record.content, kind=record.kind, topic=record.topic, score=score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]

    def aggregate_anonymized_insights(self, app_name: str) -> dict[str, int]:
        """Privacy-preserving trend mining across all users without returning user_ids."""
        counts: Counter[str] = Counter()
        for (stored_app, _user), facts in self._consolidated.items():
            if stored_app != app_name:
                continue
            for hit in facts.values():
                counts[hit.topic] += 1
        return dict(counts)

    def raw_vs_compacted_footprint(self, session: ConversationSession) -> dict[str, int]:
        """Compare raw transcript characters against compacted memories stored for the user."""
        raw_chars = sum(len(t.content) for t in session.turns)
        compacted_chars = sum(
            len(hit.content)
            for hit in self._consolidated.get((session.app_name, session.user_id), {}).values()
        )
        return {"raw_chars": raw_chars, "compacted_chars": compacted_chars}


class VertexAiRagMemoryService(MemoryService):
    """Knowledge Engine RAG memory: stores full raw conversation transcripts for vector similarity search."""

    def __init__(self, project_id: str, knowledge_corpus_id: str) -> None:
        if not project_id or not knowledge_corpus_id:
            raise ValueError("project_id and knowledge_corpus_id are required for VertexAiRagMemoryService")
        self.project_id = project_id
        self.knowledge_corpus_id = knowledge_corpus_id
        self._corpus_chunks: dict[tuple[str, str], list[str]] = {}

    def add_session_to_memory(self, session: ConversationSession) -> int:
        chunks = self._corpus_chunks.setdefault((session.app_name, session.user_id), [])
        transcript = " | ".join(f"{t.author}: {t.content}" for t in session.turns)
        chunks.append(transcript)
        return 1

    def search_memory(self, app_name: str, user_id: str, query: str, top_k: int = 5) -> list[MemoryHit]:
        q_counts = Counter(_tokens(query))
        hits: list[MemoryHit] = []
        for chunk in self._corpus_chunks.get((app_name, user_id), []):
            c_counts = Counter(_tokens(chunk))
            dot = sum(q_counts[w] * c_counts[w] for w in q_counts)
            if dot == 0:
                continue
            denom = math.sqrt(sum(v * v for v in q_counts.values())) * math.sqrt(
                sum(v * v for v in c_counts.values())
            )
            score = round(dot / max(denom, 1e-9), 4)
            hits.append(MemoryHit(content=chunk, kind="rag_transcript", topic="corpus", score=score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]


class ExternalKnowledgeBase:
    """Layer 7: Static domain knowledge (FAQs, docs) powering RAG alongside user Memory."""

    def __init__(self, documents: list[str] | None = None) -> None:
        self.documents = list(documents or [])

    def retrieve_facts(self, query: str, top_k: int = 2) -> list[str]:
        q_tokens = _tokens(query)
        scored: list[tuple[int, str]] = []
        for doc in self.documents:
            score = len(q_tokens & _tokens(doc))
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [doc for _, doc in scored[:top_k]]


class LangGraphAdapter:
    """Proves multi-framework interoperability using plain dict records from any MemoryService."""

    def __init__(self, app_name: str, memory_service: MemoryService) -> None:
        self.app_name = app_name
        self.memory_service = memory_service

    def fetch_portable_memories(self, user_id: str, query: str) -> list[dict[str, Any]]:
        """Read framework-agnostic dicts shared with ADK or other agent runtimes."""
        return [
            hit.to_framework_agnostic_dict()
            for hit in self.memory_service.search_memory(self.app_name, user_id, query)
        ]


def build_agent_turn_context(
    *,
    app_name: str,
    user_id: str,
    query: str,
    memory_service: MemoryService,
    knowledge_base: ExternalKnowledgeBase,
) -> dict[str, Any]:
    """Assemble dual context combining User Memory (user expert) + External RAG (fact expert)."""
    user_memories = [
        hit.to_framework_agnostic_dict()
        for hit in memory_service.search_memory(app_name, user_id, query)
    ]
    rag_facts = knowledge_base.retrieve_facts(query)
    return {
        "query": query,
        "user_memories": user_memories,
        "rag_facts": rag_facts,
    }
