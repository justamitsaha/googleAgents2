"""Offline model of Memory Provenance, MemoryRevision lineage, selective revocation, and confidence."""

from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass, field
from typing import Any


SOURCE_TRUST_WEIGHTS: dict[str, float] = {
    "bootstrapped": 0.95,
    "user_explicit": 0.90,
    "user_implicit": 0.65,
    "tool_output": 0.25,
}


@dataclass(frozen=True)
class IntermediateExtractedMemory:
    """Intermediate extracted insight stored inside a MemoryRevision before consolidation."""

    fact: str


@dataclass(frozen=True)
class SourceContribution:
    """Audit record tying a specific input source to an extracted claim."""

    source_id: str
    source_tier: str
    claim: str
    value: str
    timestamp: float


@dataclass(frozen=True)
class MemoryRevision:
    """Child resource capturing a historical snapshot + intermediate extraction."""

    name: str
    fact: str
    extracted_memories: tuple[IntermediateExtractedMemory, ...]
    create_time: datetime.datetime
    expire_time: datetime.datetime | None = None
    source_id: str = ""
    source_tier: str = "user_implicit"


@dataclass
class Memory:
    """Parent resource holding current consolidated state plus child MemoryRevisions."""

    name: str
    semantic_key: str
    fact: str
    scope: dict[str, str]
    topics: tuple[str, ...]
    create_time: datetime.datetime
    update_time: datetime.datetime
    revisions: list[MemoryRevision] = field(default_factory=list)
    contributions: list[SourceContribution] = field(default_factory=list)


@dataclass(frozen=True)
class VertexSessionRef:
    """Minimal Vertex Session reference carrying owner user_id for default scoping."""

    resource_name: str
    user_id: str
    events: tuple[dict[str, Any], ...]


class ProvenanceMemoryBank:
    """Tracks Memory <-> MemoryRevision lineage, trust resolution, selective revocation, and decay."""

    def __init__(
        self,
        project: str = "cymbal-prod",
        location: str = "us-central1",
        engine_id: str = "re-prov-01",
        revisions_per_candidate_count: int = 10,
        allow_tool_memory_generation: bool = False,
    ) -> None:
        self.engine_resource = f"projects/{project}/locations/{location}/reasoningEngines/{engine_id}"
        self.revisions_per_candidate_count = max(1, revisions_per_candidate_count)
        self.allow_tool_memory_generation = allow_tool_memory_generation
        self._sessions: dict[str, VertexSessionRef] = {}
        self._memories: dict[tuple[tuple[tuple[str, str], ...], str], Memory] = {}

    def register_session(self, session_id: str, user_id: str, events: list[dict[str, Any]]) -> VertexSessionRef:
        """Register a Vertex Session resource usable via vertex_session_source."""
        res_name = f"{self.engine_resource}/sessions/{session_id}"
        ref = VertexSessionRef(resource_name=res_name, user_id=user_id, events=tuple(events))
        self._sessions[res_name] = ref
        return ref

    @staticmethod
    def _norm_scope(scope: dict[str, str]) -> tuple[tuple[str, str], ...]:
        return tuple(sorted((k, str(v)) for k, v in scope.items()))

    def generate(
        self,
        *,
        direct_contents_source: dict[str, Any] | None = None,
        vertex_session_source: dict[str, str] | None = None,
        direct_memories_source: dict[str, Any] | None = None,
        scope: dict[str, str] | None = None,
        source_id: str | None = None,
        source_tier: str = "user_implicit",
        semantic_key: str = "general_profile",
        topics: tuple[str, ...] = ("USER_PERSONAL_INFO",),
        now: float = 1000.0,
    ) -> Memory:
        """Generate/consolidate a Memory from any of the three ADK source input modes."""
        if source_tier not in SOURCE_TRUST_WEIGHTS:
            raise ValueError(f"Unsupported source_tier: {source_tier}")
        if source_tier == "tool_output" and not self.allow_tool_memory_generation:
            raise ValueError(
                "Generating long-term memories from tool_output is discouraged; use short-term cache instead"
            )

        resolved_scope, raw_claims = self._extract_source_claims(
            direct_contents_source=direct_contents_source,
            vertex_session_source=vertex_session_source,
            direct_memories_source=direct_memories_source,
            scope=scope,
        )
        sid = source_id or f"src-{uuid.uuid4().hex[:6]}"
        norm = self._norm_scope(resolved_scope)
        store_key = (norm, semantic_key)

        contributions = [
            SourceContribution(
                source_id=sid,
                source_tier=source_tier,
                claim=claim,
                value=value,
                timestamp=now,
            )
            for claim, value in raw_claims
        ]
        extracted = tuple(IntermediateExtractedMemory(fact=c) for c, _ in raw_claims)

        existing = self._memories.get(store_key)
        ts_dt = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)
        if existing is None:
            mem_id = f"mem-{uuid.uuid4().hex[:6]}"
            mem = Memory(
                name=f"{self.engine_resource}/memories/{mem_id}",
                semantic_key=semantic_key,
                fact="",
                scope=dict(resolved_scope),
                topics=topics,
                create_time=ts_dt,
                update_time=ts_dt,
            )
            self._memories[store_key] = mem
        else:
            mem = existing

        mem.contributions.extend(contributions)
        consolidated_fact = self._consolidate_contributions(mem)
        mem.fact = consolidated_fact
        mem.update_time = ts_dt

        rev_num = len(mem.revisions) + 1
        mem.revisions.append(
            MemoryRevision(
                name=f"{mem.name}/revisions/rev-{rev_num}",
                fact=consolidated_fact,
                extracted_memories=extracted,
                create_time=ts_dt,
                source_id=sid,
                source_tier=source_tier,
            )
        )
        return mem

    def _extract_source_claims(
        self,
        *,
        direct_contents_source: dict[str, Any] | None,
        vertex_session_source: dict[str, str] | None,
        direct_memories_source: dict[str, Any] | None,
        scope: dict[str, str] | None,
    ) -> tuple[dict[str, str], list[tuple[str, str]]]:
        claims: list[tuple[str, str]] = []
        resolved_scope = dict(scope) if scope else {}

        if vertex_session_source:
            sess_ref = self._sessions[vertex_session_source["session"]]
            if not resolved_scope:
                resolved_scope = {"user_id": sess_ref.user_id}
            events = sess_ref.events
        elif direct_contents_source:
            events = tuple(direct_contents_source.get("events", []))
        else:
            events = ()

        if not resolved_scope:
            raise ValueError("scope is required when not using vertex_session_source")

        for evt in events:
            text = " ".join(p.get("text", "") for p in evt.get("content", {}).get("parts", [])).strip()
            if text:
                claims.extend(self._parse_claim_pairs(text))

        if direct_memories_source:
            for item in direct_memories_source.get("direct_memories", []):
                fact = item.get("fact", "").strip()
                if fact:
                    claims.extend(self._parse_claim_pairs(fact))

        if not claims:
            raise ValueError("No claims provided in source payload")
        return resolved_scope, claims

    @staticmethod
    def _parse_claim_pairs(text: str) -> list[tuple[str, str]]:
        # Supports "key=value; ..." structured claims or plain fact strings
        pairs: list[tuple[str, str]] = []
        for segment in [s.strip() for s in text.split(";") if s.strip()]:
            if "=" in segment:
                k, v = segment.split("=", 1)
                pairs.append((k.strip(), v.strip()))
            else:
                pairs.append(("note", segment))
        return pairs

    def _consolidate_contributions(self, memory: Memory) -> str:
        """Resolve conflicts via trust hierarchy -> recency over last revisions_per_candidate_count."""
        window = memory.contributions[-self.revisions_per_candidate_count :]
        winners: dict[str, SourceContribution] = {}
        for item in window:
            prev = winners.get(item.claim)
            if prev is None:
                winners[item.claim] = item
                continue
            prev_score = (SOURCE_TRUST_WEIGHTS[prev.source_tier], prev.timestamp)
            cur_score = (SOURCE_TRUST_WEIGHTS[item.source_tier], item.timestamp)
            if cur_score >= prev_score:
                winners[item.claim] = item

        ordered = [f"{k}={winners[k].value}" if k != "note" else winners[k].value for k in winners]
        return "; ".join(ordered)

    def revoke_source(self, source_id: str, now: float = 1100.0) -> dict[str, list[str]]:
        """Selectively revoke source_id: regenerate surviving memories, delete only if empty."""
        regenerated: list[str] = []
        deleted: list[str] = []
        ts_dt = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)

        for store_key in list(self._memories.keys()):
            mem = self._memories[store_key]
            if not any(c.source_id == source_id for c in mem.contributions):
                continue

            surviving = [c for c in mem.contributions if c.source_id != source_id]
            if not surviving:
                deleted.append(mem.name)
                del self._memories[store_key]
                continue

            mem.contributions = surviving
            mem.fact = self._consolidate_contributions(mem)
            mem.update_time = ts_dt
            mem.revisions.append(
                MemoryRevision(
                    name=f"{mem.name}/revisions/rev-{len(mem.revisions) + 1}",
                    fact=mem.fact,
                    extracted_memories=(),
                    create_time=ts_dt,
                    source_id=f"revoke:{source_id}",
                    source_tier="bootstrapped",
                )
            )
            regenerated.append(mem.name)

        return {"regenerated": regenerated, "deleted": deleted}

    def score_confidence(self, memory: Memory, *, now: float, half_life_seconds: float = 86400.0) -> float:
        """Compute dynamic confidence = trust + corroboration bonus - age decay."""
        if not memory.contributions:
            return 0.0
        window = memory.contributions[-self.revisions_per_candidate_count :]
        base_trust = max(SOURCE_TRUST_WEIGHTS[c.source_tier] for c in window)
        # Corroboration bonus capped at +0.20 as independent sources/revisions repeat the claim
        unique_sources = len({c.source_id for c in window})
        corroboration_bonus = min(0.20, 0.05 * max(0, unique_sources - 1))

        newest_ts = max(c.timestamp for c in window)
        age = max(0.0, now - newest_ts)
        decay_factor = 0.5 ** (age / max(1.0, half_life_seconds))
        score = min(1.0, (base_trust + corroboration_bonus) * decay_factor)
        return round(score, 4)

    def prune_low_confidence(self, *, min_confidence: float = 0.45, now: float) -> list[str]:
        """Remove memories whose time-decayed confidence fell below min_confidence."""
        pruned: list[str] = []
        for store_key in list(self._memories.keys()):
            mem = self._memories[store_key]
            if self.score_confidence(mem, now=now) < min_confidence:
                pruned.append(mem.name)
                del self._memories[store_key]
        return pruned

    def build_system_prompt_context(
        self,
        *,
        scope: dict[str, str],
        now: float,
        min_confidence: float = 0.45,
    ) -> dict[str, Any]:
        """Inject curated facts + dynamic confidence into LLM system prompt (hidden from end user)."""
        norm = self._norm_scope(scope)
        lines: list[str] = []
        scored: list[dict[str, Any]] = []
        for (mem_scope, _), mem in self._memories.items():
            if mem_scope != norm:
                continue
            conf = self.score_confidence(mem, now=now)
            if conf < min_confidence:
                continue
            lines.append(f"- {mem.fact} [confidence={conf}]")
            scored.append({"memory": mem.name, "fact": mem.fact, "confidence": conf})
        return {
            "system_prompt_block": "\n".join(lines),
            "injected_records": scored,
        }
