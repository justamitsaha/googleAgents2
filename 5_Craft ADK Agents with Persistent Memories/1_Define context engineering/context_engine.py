"""Context engineering payload builder, anti-context-rot compressor, and ADK persistence triad."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable


def estimate_tokens(text: str) -> int:
    """Deterministic token-count estimator (~4 chars per token)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


@dataclass(frozen=True)
class BehaviorContext:
    """Category 1: dictates reasoning patterns and available actions."""

    system_instruction: str
    tool_schemas: tuple[dict[str, Any], ...] = ()
    few_shot_examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceContext:
    """Category 2: substantive facts and on-demand domain skills to reason over."""

    long_term_memories: tuple[str, ...] = ()
    rag_documents: tuple[str, ...] = ()
    loaded_skills: tuple[str, ...] = ()
    tool_outputs: tuple[str, ...] = ()
    sub_agent_outputs: tuple[str, ...] = ()
    artifacts: tuple[str, ...] = ()


@dataclass(frozen=True)
class ImmediateContext:
    """Category 3: grounds the model in the current interaction."""

    history_summary: str
    recent_turns: tuple[dict[str, str], ...]
    scratchpad: dict[str, Any]
    user_prompt: str


@dataclass(frozen=True)
class ContextPayload:
    """State-aware payload assembled dynamically for a single LLM turn."""

    behavior: BehaviorContext
    evidence: EvidenceContext
    immediate: ImmediateContext
    total_estimated_tokens: int
    was_compressed: bool


class SessionStore:
    """ADK Session: temporary turn-by-turn scratchpad scoped to a single conversation."""

    def __init__(self) -> None:
        self._turns: dict[str, list[dict[str, str]]] = {}
        self._scratchpads: dict[str, dict[str, Any]] = {}

    def get_turns(self, session_id: str) -> list[dict[str, str]]:
        return list(self._turns.get(session_id, []))

    def append_turn(self, session_id: str, role: str, text: str) -> None:
        self._turns.setdefault(session_id, []).append({"role": role, "text": text})

    def get_scratchpad(self, session_id: str) -> dict[str, Any]:
        return dict(self._scratchpads.get(session_id, {}))

    def set_scratchpad_value(self, session_id: str, key: str, value: Any) -> None:
        self._scratchpads.setdefault(session_id, {})[key] = value


class MemoryBank:
    """ADK Memory: cross-session long-term filing cabinet per user."""

    def __init__(self) -> None:
        self._memories: dict[str, list[str]] = {}

    def consolidate(self, user_id: str, facts: list[str]) -> None:
        bag = self._memories.setdefault(user_id, [])
        for fact in facts:
            if fact and fact not in bag:
                bag.append(fact)

    def retrieve(self, user_id: str, query: str, limit: int = 3) -> list[str]:
        """Return only memories relevant to the query (prevents context noise)."""
        terms = {t for t in query.lower().split() if len(t) > 2}
        scored: list[tuple[int, str]] = []
        for mem in self._memories.get(user_id, []):
            overlap = sum(1 for t in terms if t in mem.lower())
            if overlap > 0:
                scored.append((overlap, mem))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item[1] for item in scored[:limit]]


class SkillsRegistry:
    """On-demand skill repository loading domain expertise only when relevant."""

    def __init__(self) -> None:
        self._skills: dict[str, tuple[tuple[str, ...], str]] = {}

    def register(self, name: str, keywords: tuple[str, ...], content: str) -> None:
        self._skills[name] = (tuple(k.lower() for k in keywords), content)

    def load_relevant(self, query: str) -> list[str]:
        lowered = query.lower()
        return [
            f"[{name}] {content}"
            for name, (keywords, content) in self._skills.items()
            if any(kw in lowered for kw in keywords)
        ]


def compress_history(
    turns: list[dict[str, str]],
    *,
    history_budget_tokens: int,
    keep_recent_turns: int = 2,
) -> tuple[str, tuple[dict[str, str], ...], bool]:
    """Summarize older turns and keep recent turns verbatim to prevent context rot."""
    raw_tokens = sum(estimate_tokens(t["text"]) for t in turns)
    if raw_tokens <= history_budget_tokens or len(turns) <= keep_recent_turns:
        return "", tuple(turns), False

    older = turns[:-keep_recent_turns]
    recent = turns[-keep_recent_turns:]

    summary_snippets = [f"{t['role']}: {t['text'][:48].strip()}..." for t in older]
    summary = "Earlier summary: " + " | ".join(summary_snippets)
    max_summary_chars = max(40, history_budget_tokens * 2)
    if len(summary) > max_summary_chars:
        summary = summary[: max_summary_chars - 3] + "..."

    # If recent turns themselves still exceed budget, trim oldest of recent or truncate text.
    recent_list = list(recent)
    while (
        sum(estimate_tokens(t["text"]) for t in recent_list) + estimate_tokens(summary)
        > history_budget_tokens
        and len(recent_list) > 1
    ):
        recent_list.pop(0)

    return summary, tuple(recent_list), True


class ContextManager:
    """Orchestrates the 4-stage per-turn context lifecycle."""

    def __init__(
        self,
        *,
        system_instruction: str,
        tool_schemas: tuple[dict[str, Any], ...] = (),
        few_shot_examples: tuple[str, ...] = (),
        sessions: SessionStore | None = None,
        memory_bank: MemoryBank | None = None,
        skills_registry: SkillsRegistry | None = None,
        rag_docs: list[str] | None = None,
        history_budget_tokens: int = 120,
    ) -> None:
        self.behavior = BehaviorContext(
            system_instruction=system_instruction,
            tool_schemas=tool_schemas,
            few_shot_examples=few_shot_examples,
        )
        self.sessions = sessions or SessionStore()
        self.memory_bank = memory_bank or MemoryBank()
        self.skills_registry = skills_registry or SkillsRegistry()
        self.rag_docs = rag_docs or []
        self.history_budget_tokens = history_budget_tokens
        self.background_jobs: list[dict[str, Any]] = []

    def retrieve(self, user_id: str, session_id: str, user_prompt: str) -> dict[str, Any]:
        """Stage 1: Retrieve relevant memories, RAG docs, skills, and session state."""
        terms = {t for t in user_prompt.lower().split() if len(t) > 2}
        rag_hits = [
            doc for doc in self.rag_docs
            if any(t in doc.lower() for t in terms)
        ]
        return {
            "memories": self.memory_bank.retrieve(user_id, user_prompt),
            "rag_docs": rag_hits,
            "skills": self.skills_registry.load_relevant(user_prompt),
            "turns": self.sessions.get_turns(session_id),
            "scratchpad": self.sessions.get_scratchpad(session_id),
        }

    def assemble(self, retrieved: dict[str, Any], user_prompt: str) -> ContextPayload:
        """Stage 2 (blocking hot-path): Compress history and assemble 3-category payload."""
        summary, recent_turns, compressed = compress_history(
            retrieved["turns"],
            history_budget_tokens=self.history_budget_tokens,
        )
        evidence = EvidenceContext(
            long_term_memories=tuple(retrieved["memories"]),
            rag_documents=tuple(retrieved["rag_docs"]),
            loaded_skills=tuple(retrieved["skills"]),
        )
        immediate = ImmediateContext(
            history_summary=summary,
            recent_turns=recent_turns,
            scratchpad=retrieved["scratchpad"],
            user_prompt=user_prompt,
        )

        token_chunks = [
            self.behavior.system_instruction,
            *self.behavior.few_shot_examples,
            *evidence.long_term_memories,
            *evidence.rag_documents,
            *evidence.loaded_skills,
            immediate.history_summary,
            *(t["text"] for t in immediate.recent_turns),
            immediate.user_prompt,
        ]
        total_tokens = sum(estimate_tokens(chunk) for chunk in token_chunks)
        return ContextPayload(
            behavior=self.behavior,
            evidence=evidence,
            immediate=immediate,
            total_estimated_tokens=total_tokens,
            was_compressed=compressed,
        )

    def run_turn(
        self,
        *,
        user_id: str,
        session_id: str,
        user_prompt: str,
        llm_fn: Callable[[ContextPayload], dict[str, Any]],
    ) -> dict[str, Any]:
        """Execute all 4 stages: Retrieve -> Assemble (hot-path) -> Execute -> Background Persist."""
        # Stages 1 & 2: blocking hot-path before LLM call
        retrieved = self.retrieve(user_id, session_id, user_prompt)
        payload = self.assemble(retrieved, user_prompt)

        # Stage 3: Execute LLM / tool loop
        llm_out = llm_fn(payload)
        answer = str(llm_out["answer"])
        new_memories = list(llm_out.get("extracted_memories", []))

        # Stage 4: Update session + background memory consolidation
        self.sessions.append_turn(session_id, "user", user_prompt)
        self.sessions.append_turn(session_id, "model", answer)
        if new_memories:
            self.memory_bank.consolidate(user_id, new_memories)
            self.background_jobs.append({"user_id": user_id, "consolidated": new_memories})

        return {
            "answer": answer,
            "payload": payload,
            "consolidated_memories": new_memories,
        }
