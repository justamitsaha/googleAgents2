"""Offline model of ADK/Memory Bank retrieval methods, OR-of-ANDs filters, 3D scoring, and timing."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP_WORDS = frozenset({"a", "an", "and", "for", "i", "is", "my", "of", "should", "the", "to", "what"})


def _tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOP_WORDS}


@dataclass(frozen=True)
class Memory:
    """Stored memory resource with scope, metadata, created timestamp, and importance."""

    name: str
    fact: str
    scope: dict[str, str]
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = 0.0
    importance: float = 0.5  # [0.0, 1.0] assigned at generation time


@dataclass(frozen=True)
class RetrievedMemory:
    """Mirrors RetrieveMemoriesResponseRetrievedMemory(memory=Memory(...), distance=float)."""

    memory: Memory
    distance: float
    combined_score: float = 0.0


@dataclass(frozen=True)
class RetrieveProfilesResult:
    profiles: dict[str, dict[str, Any]]


@dataclass
class RetrievalStats:
    retrieve_calls: int = 0
    query_rewrite_llm_calls: int = 0
    rerank_llm_calls: int = 0
    cache_hits: int = 0


def _unwrap_typed_value(value_obj: Any) -> Any:
    if isinstance(value_obj, dict):
        for k in ("string_value", "double_value", "bool_value", "timestamp_value"):
            if k in value_obj:
                return value_obj[k]
    return value_obj


def _matches_filter_groups(metadata: dict[str, Any], filter_groups: list[dict[str, Any]]) -> bool:
    """Evaluate outer list with OR logic and each group's inner filters list with AND logic."""
    if not filter_groups:
        return True
    for group in filter_groups:
        filters = group.get("filters", [])
        if all(
            f["key"] in metadata and _unwrap_typed_value(metadata[f["key"]]) == _unwrap_typed_value(f["value"])
            for f in filters
        ):
            return True
    return False


class _MemoriesEndpoint:
    def __init__(self, engine_name: str) -> None:
        self.engine_name = engine_name
        self._memories: dict[str, Memory] = {}
        self._profiles: dict[tuple[tuple[str, str], ...], dict[str, dict[str, Any]]] = {}
        self._cache: dict[tuple[Any, ...], list[RetrievedMemory]] = {}
        self.stats = RetrievalStats()

    @staticmethod
    def _norm_scope(scope: dict[str, str]) -> tuple[tuple[str, str], ...]:
        return tuple(sorted((k, str(v)) for k, v in scope.items()))

    def add_memory(
        self,
        *,
        fact: str,
        scope: dict[str, str],
        metadata: dict[str, Any] | None = None,
        created_at: float = 1000.0,
        importance: float = 0.5,
    ) -> Memory:
        """Seed a generated memory for retrieval tests."""
        mem_id = f"mem-{uuid.uuid4().hex[:6]}"
        name = f"{self.engine_name}/memories/{mem_id}"
        mem = Memory(
            name=name,
            fact=fact,
            scope=dict(scope),
            metadata=dict(metadata or {}),
            created_at=created_at,
            importance=importance,
        )
        self._memories[name] = mem
        self._cache.clear()
        return mem

    def set_profile(self, *, scope: dict[str, str], schema_id: str, profile: dict[str, Any]) -> None:
        self._profiles.setdefault(self._norm_scope(scope), {})[schema_id] = dict(profile)

    def get(self, *, name: str) -> Memory:
        """Get full content of one memory by resource name."""
        if name not in self._memories:
            raise KeyError(f"Memory not found: {name}")
        return self._memories[name]

    def list(self, *, page_size: int = 2) -> list[list[Memory]]:
        """Iterate stored memories across pages."""
        all_items = list(self._memories.values())
        return [all_items[i : i + page_size] for i in range(0, len(all_items), page_size)]

    def retrieve_profiles(self, *, name: str, scope: dict[str, str]) -> RetrieveProfilesResult:
        """Retrieve consolidated structured profiles for scope."""
        del name
        profiles = self._profiles.get(self._norm_scope(scope), {})
        return RetrieveProfilesResult(profiles={k: dict(v) for k, v in profiles.items()})

    def retrieve(
        self,
        *,
        name: str,
        scope: dict[str, str],
        config: dict[str, Any] | None = None,
        similarity_search_params: dict[str, Any] | None = None,
        weights: tuple[float, float, float] = (0.5, 0.25, 0.25),  # (relevance, recency, importance)
        now: float = 2000.0,
        query_rewriter: Callable[[str], str] | None = None,
        reranker: Callable[[str, list[RetrievedMemory]], list[RetrievedMemory]] | None = None,
        use_cache: bool = False,
    ) -> list[RetrievedMemory]:
        """Scope-isolated retrieval supporting OR-of-ANDs filters, 3D scoring, refinements, and cache."""
        del name
        norm = self._norm_scope(scope)
        cfg = dict(config or {})
        sim_params = dict(similarity_search_params or {})
        raw_query = str(sim_params.get("search_query", ""))
        top_k = int(sim_params.get("top_k", 3))
        filter_groups = cfg.get("filter_groups", [])

        cache_key = (norm, raw_query, top_k, weights, bool(query_rewriter), bool(reranker))
        if use_cache and not filter_groups and cache_key in self._cache:
            self.stats.cache_hits += 1
            return list(self._cache[cache_key])

        self.stats.retrieve_calls += 1

        effective_query = raw_query
        if query_rewriter and raw_query:
            self.stats.query_rewrite_llm_calls += 1
            effective_query = query_rewriter(raw_query)

        scoped = [
            m
            for m in self._memories.values()
            if self._norm_scope(m.scope) == norm and _matches_filter_groups(m.metadata, filter_groups)
        ]

        w_rel, w_rec, w_imp = weights
        q_tokens = _tokens(effective_query)

        scored: list[RetrievedMemory] = []
        for mem in scoped:
            m_tokens = _tokens(mem.fact)
            if q_tokens:
                overlap = len(q_tokens & m_tokens)
                relevance = overlap / max(1, len(q_tokens))
            else:
                relevance = 1.0
            distance = round(max(0.0, 1.0 - relevance), 4)

            age = max(0.0, now - mem.created_at)
            recency = 1.0 / (1.0 + (age / 1000.0))
            combined = round((w_rel * relevance) + (w_rec * recency) + (w_imp * mem.importance), 4)
            scored.append(RetrievedMemory(memory=mem, distance=distance, combined_score=combined))

        # Keep relevant matches first (if query supplied, exclude pure zero-relevance unless reranker expands)
        scored.sort(key=lambda item: (item.combined_score, -item.distance), reverse=True)
        if q_tokens and reranker is None:
            scored = [item for item in scored if item.distance < 1.0]

        if reranker and scored:
            self.stats.rerank_llm_calls += 1
            scored = reranker(effective_query, scored)

        final = scored[:top_k]
        if use_cache and not filter_groups:
            self._cache[cache_key] = list(final)
        return final


class MemoryRetrievalClient:
    """Offline client mirroring client.agent_engines.memories.{get,list,retrieve,retrieve_profiles}."""

    def __init__(self, project: str = "cymbal-prod", location: str = "us-central1", engine_id: str = "re-ret-1") -> None:
        self.engine_name = f"projects/{project}/locations/{location}/reasoningEngines/{engine_id}"
        self.memories = _MemoriesEndpoint(self.engine_name)


@dataclass
class LlmRequestConfig:
    system_instruction: str = "You are a helpful assistant."


@dataclass
class LlmRequest:
    user_prompt: str
    config: LlmRequestConfig = field(default_factory=LlmRequestConfig)


@dataclass
class AgentTurnTrace:
    reply: str
    llm_calls: int
    system_instruction_used: str
    tool_invoked: str | None = None
    memories_loaded: int = 0


class PreloadMemoryTool:
    """Proactive built-in tool: retrieves similarity-matched memories before every model turn."""

    name = "preload_memory"

    def run(self, memories_api: _MemoriesEndpoint, *, scope: dict[str, str], query: str) -> list[str]:
        hits = memories_api.retrieve(
            name=memories_api.engine_name,
            scope=scope,
            similarity_search_params={"search_query": query, "top_k": 3},
        )
        return [h.memory.fact for h in hits]


class LoadMemoryTool:
    """Reactive built-in tool invoked only when the agent detects a need for past user context."""

    name = "load_memory"
    description = "Retrieves stored user memories such as dietary preferences, seat choices, and workflows."

    def run(self, memories_api: _MemoriesEndpoint, *, scope: dict[str, str], query: str) -> list[str]:
        hits = memories_api.retrieve(
            name=memories_api.engine_name,
            scope=scope,
            similarity_search_params={"search_query": query, "top_k": 3},
        )
        return [h.memory.fact for h in hits]


def before_model_retrieve_callback(
    memories_api: _MemoriesEndpoint,
    scope: dict[str, str],
    llm_request: LlmRequest,
    *,
    use_cache: bool = False,
) -> None:
    """Mirrors before_model_callback injecting formatted memories into system_instruction."""
    results = memories_api.retrieve(
        name=memories_api.engine_name,
        scope=scope,
        use_cache=use_cache,
    )
    facts = [f"* {item.memory.fact}" for item in results]
    if not facts:
        return
    llm_request.config.system_instruction += "\nHere is information that you have about the user:\n"
    llm_request.config.system_instruction += "\n".join(facts)


class TimingAgent:
    """Compares Proactive (Preload / callback) vs Reactive (LoadMemoryTool) latency & call patterns."""

    _MEMORY_NEED_KEYWORDS = frozenset({"dinner", "food", "prefer", "seat", "diet", "order", "desk", "allergy"})

    def __init__(
        self,
        *,
        mode: str,  # proactive_callback | proactive_preload | reactive_tool
        memories_api: _MemoriesEndpoint,
        scope: dict[str, str],
        use_cache: bool = False,
    ) -> None:
        if mode not in ("proactive_callback", "proactive_preload", "reactive_tool"):
            raise ValueError(f"Unsupported timing mode: {mode}")
        self.mode = mode
        self.memories_api = memories_api
        self.scope = dict(scope)
        self.use_cache = use_cache
        self._preload_tool = PreloadMemoryTool()
        self._load_tool = LoadMemoryTool()

    def handle_turn(self, prompt: str) -> AgentTurnTrace:
        req = LlmRequest(user_prompt=prompt)
        if self.mode == "proactive_callback":
            before_model_retrieve_callback(self.memories_api, self.scope, req, use_cache=self.use_cache)
            return AgentTurnTrace(
                reply=f"Answered with pre-injected system instructions ({len(req.config.system_instruction)} chars).",
                llm_calls=1,
                system_instruction_used=req.config.system_instruction,
                memories_loaded=req.config.system_instruction.count("* "),
            )

        if self.mode == "proactive_preload":
            loaded = self._preload_tool.run(self.memories_api, scope=self.scope, query=prompt)
            if loaded:
                req.config.system_instruction += "\n" + "\n".join(f"* {f}" for f in loaded)
            return AgentTurnTrace(
                reply=f"Answered with PreloadMemoryTool facts: {loaded}",
                llm_calls=1,
                system_instruction_used=req.config.system_instruction,
                tool_invoked="preload_memory",
                memories_loaded=len(loaded),
            )

        # Reactive (Memory as a Tool)
        if not (_tokens(prompt) & self._MEMORY_NEED_KEYWORDS):
            return AgentTurnTrace(
                reply=f"Answered directly without querying memory for: {prompt}",
                llm_calls=1,
                system_instruction_used=req.config.system_instruction,
                tool_invoked=None,
                memories_loaded=0,
            )

        loaded = self._load_tool.run(self.memories_api, scope=self.scope, query=prompt)
        return AgentTurnTrace(
            reply=f"Called load_memory and answered using: {loaded}",
            llm_calls=2,  # Turn 1 decides to invoke tool; Turn 2 answers with tool response
            system_instruction_used=req.config.system_instruction,
            tool_invoked="load_memory",
            memories_loaded=len(loaded),
        )
