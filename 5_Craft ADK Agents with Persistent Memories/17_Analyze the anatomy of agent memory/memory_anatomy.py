"""Offline model of Memory Bank schemas, organization patterns, triggers, scopes, and modality."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any


JOB_STATUS_VALUES = frozenset({"unemployed", "part_time", "full_time", "student"})


def build_user_profile_schema() -> dict[str, Any]:
    """OpenAPI-style schema matching UserProfile.model_json_schema()."""
    return {
        "title": "UserProfile",
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Name of the user."},
            "technical_stack": {
                "type": "string",
                "description": "Comma-separated list tools or languages used by the user.",
            },
            "primary_goal": {"type": "string", "description": "The main objective the user is pursuing."},
            "expertise_level": {"type": "string", "description": "Current skill level (e.g., Junior, Senior)."},
            "job_status": {
                "type": "string",
                "enum": sorted(JOB_STATUS_VALUES),
                "description": "The job status of the individual",
            },
        },
        "required": ["name", "technical_stack", "primary_goal", "expertise_level", "job_status"],
    }


def validate_against_schema(payload: dict[str, Any], schema: dict[str, Any]) -> None:
    """Validate structured profile updates against OpenAPI/JSON schema enums and types."""
    props = schema.get("properties", {})
    for key, value in payload.items():
        if key not in props:
            raise ValueError(f"Unknown structured profile field: {key}")
        spec = props[key]
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError(f"Invalid value '{value}' for '{key}'; expected one of {spec['enum']}")
        if spec.get("type") == "string" and not isinstance(value, str):
            raise ValueError(f"Field '{key}' must be a string")


@dataclass(frozen=True)
class MemoryRecord:
    """Atomic descriptive memory unit: Content + Metadata."""

    memory_id: str
    content: str
    metadata: dict[str, str]
    structured_data: dict[str, Any] = field(default_factory=dict)
    media_attachments: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class _ApiResource:
    name: str


@dataclass
class AgentEngine:
    """Simulated Vertex AI Agent Engine bound to a memory_bank_config."""

    api_resource: _ApiResource
    schema_configs: dict[str, dict[str, Any]]
    multimodal_mode: str = "source_only"  # source_only | retain_media


class _MemoriesResource:
    """Implements generate, ingest_events, retrieve, and retrieve_profiles."""

    def __init__(self, engines: dict[str, AgentEngine]) -> None:
        self._engines = engines
        # keyed by (engine_name, canonical_scope)
        self._profiles: dict[tuple[str, tuple[tuple[str, str], ...]], dict[str, dict[str, Any]]] = {}
        self._collections: dict[tuple[str, tuple[tuple[str, str], ...]], list[MemoryRecord]] = {}
        self._rolling_summaries: dict[tuple[str, tuple[tuple[str, str], ...]], list[str]] = {}
        # stream buffer keyed by (engine_name, stream_id, canonical_scope)
        self._streams: dict[tuple[str, str, tuple[tuple[str, str], ...]], list[dict[str, Any]]] = {}
        self._seen_event_ids: set[tuple[str, str, str]] = set()

    @staticmethod
    def _norm_scope(scope: dict[str, str]) -> tuple[tuple[str, str], ...]:
        if not scope:
            raise ValueError("scope must define at least one scope key (user_id, session_id, or app_id)")
        return tuple(sorted((k, str(v)) for k, v in scope.items()))

    def _scope_label(self, scope: dict[str, str]) -> str:
        if "user_id" in scope:
            return "user"
        if "session_id" in scope:
            return "session"
        return "application"

    def generate(
        self,
        *,
        name: str,
        events: list[dict[str, Any]],
        scope: dict[str, str],
        multimodal_mode: str | None = None,
    ) -> dict[str, Any]:
        """Process events immediately into profiles, collections, and rolling summary."""
        engine = self._engines[name]
        norm_scope = self._norm_scope(scope)
        mode = multimodal_mode or engine.multimodal_mode
        created_records: list[MemoryRecord] = []

        for evt in events:
            content = evt.get("content", {})
            parts = content.get("parts", [])
            texts = [p["text"] for p in parts if "text" in p]
            media = [
                {k: v}
                for p in parts
                for k, v in p.items()
                if k in ("inline_data", "file_data")
            ]

            joined_text = " ".join(texts).strip()
            self._update_structured_profiles(engine, norm_scope, joined_text)

            derivation = "explicit" if "remember" in joined_text.lower() else "implicit"
            knowledge_type = self._classify_knowledge_type(joined_text, media)
            stored_text, attachments = self._format_multimodal_content(joined_text, media, mode)
            if not stored_text:
                continue

            record = MemoryRecord(
                memory_id=f"mem-{uuid.uuid4().hex[:8]}",
                content=stored_text,
                metadata={
                    "scope_level": self._scope_label(scope),
                    "knowledge_type": knowledge_type,
                    "derivation": derivation,
                    "extraction": "external",
                    "modality_mode": mode,
                },
                media_attachments=attachments,
            )
            self._collections.setdefault((name, norm_scope), []).append(record)
            created_records.append(record)

            summary_bucket = self._rolling_summaries.setdefault((name, norm_scope), [])
            if stored_text not in summary_bucket:
                summary_bucket.append(stored_text)

        return {"generated_count": len(created_records), "records": created_records}

    def ingest_events(
        self,
        *,
        name: str,
        stream_id: str,
        direct_contents_source: dict[str, Any],
        generation_trigger_config: dict[str, Any],
        scope: dict[str, str],
    ) -> dict[str, Any]:
        """Buffer direct_contents_source events with event_id dedup until event_count fires."""
        if name not in self._engines:
            raise KeyError(f"Unknown agent engine: {name}")
        norm_scope = self._norm_scope(scope)
        rule = generation_trigger_config.get("generation_rule", {})
        threshold = int(rule.get("event_count", 1))
        buffer_key = (name, stream_id, norm_scope)
        buf = self._streams.setdefault(buffer_key, [])

        deduped_added = 0
        for evt in direct_contents_source.get("events", []):
            evt_id = evt.get("event_id")
            if evt_id:
                seen_key = (name, stream_id, str(evt_id))
                if seen_key in self._seen_event_ids:
                    continue
                self._seen_event_ids.add(seen_key)
            buf.append(evt)
            deduped_added += 1

        triggered = False
        generated_count = 0
        if len(buf) >= threshold:
            to_process = list(buf)
            buf.clear()
            result = self.generate(name=name, events=to_process, scope=scope)
            triggered = True
            generated_count = result["generated_count"]

        return {
            "accepted_events": deduped_added,
            "buffered_events": len(buf),
            "triggered_generation": triggered,
            "generated_count": generated_count,
        }

    def retrieve_profiles(self, *, name: str, scope: dict[str, str]) -> dict[str, Any]:
        """Return consolidated structured profiles mapped to schema IDs."""
        norm_scope = self._norm_scope(scope)
        profiles = self._profiles.get((name, norm_scope), {})
        return {"profiles": {sid: dict(data) for sid, data in profiles.items()}}

    def retrieve(self, *, name: str, scope: dict[str, str]) -> list[MemoryRecord]:
        """Return unstructured collection memories for scope (plus app-level globals if requested)."""
        norm_scope = self._norm_scope(scope)
        return list(self._collections.get((name, norm_scope), []))

    def get_rolling_summary(self, *, name: str, scope: dict[str, str]) -> str:
        """Return the single evolving natural-language relationship summary."""
        norm_scope = self._norm_scope(scope)
        entries = self._rolling_summaries.get((name, norm_scope), [])
        return " | ".join(entries)

    def _update_structured_profiles(
        self,
        engine: AgentEngine,
        norm_scope: tuple[tuple[str, str], ...],
        text: str,
    ) -> None:
        if "user-profile" not in engine.schema_configs or not text:
            return
        updates = self._parse_profile_updates(text)
        if not updates:
            return
        schema = engine.schema_configs["user-profile"]
        validate_against_schema(updates, schema)
        user_profiles = self._profiles.setdefault((engine.api_resource.name, norm_scope), {})
        current = user_profiles.setdefault("user-profile", {})
        current.update(updates)

    @staticmethod
    def _parse_profile_updates(text: str) -> dict[str, Any]:
        updates: dict[str, Any] = {}
        # Accepts key=value tokens like name="Maya", job_status="student" or key=value pairs
        for field_name in ("name", "technical_stack", "primary_goal", "expertise_level", "job_status"):
            marker = f"{field_name}="
            if marker not in text:
                continue
            rest = text.split(marker, 1)[1].strip()
            if rest.startswith(('"', "'")):
                quote = rest[0]
                end = rest.find(quote, 1)
                val = rest[1:end] if end != -1 else rest[1:]
            else:
                val = rest.split(";")[0].split(",")[0].strip()
            updates[field_name] = val
        return updates

    @staticmethod
    def _classify_knowledge_type(text: str, media: list[dict[str, Any]]) -> str:
        lowered = text.lower()
        if any(k in lowered for k in ("workflow", "run tool", "steps", "how to")):
            return "procedural"
        if any(k in lowered for k in ("yesterday", "delay", "anniversary", "last session")) or media:
            return "episodic"
        return "semantic"

    @staticmethod
    def _format_multimodal_content(
        text: str,
        media: list[dict[str, Any]],
        mode: str,
    ) -> tuple[str, tuple[dict[str, Any], ...]]:
        if not media:
            return text, ()
        if mode == "source_only":
            media_kinds = [next(iter(m.keys())) for m in media]
            mime_types = [
                m[kind].get("mime_type", "binary/unknown")
                for m, kind in zip(media, media_kinds)
            ]
            insight = f"Insight derived from {', '.join(mime_types)} source: {text or 'media input'}"
            return insight, ()
        if mode == "retain_media":
            return f"Media memory ({text or 'attachment'})", tuple(media)
        raise ValueError(f"Unsupported multimodal_mode: {mode}")


class _AgentEnginesResource:
    def __init__(self) -> None:
        self._engines: dict[str, AgentEngine] = {}
        self.memories = _MemoriesResource(self._engines)

    def create(self, *, config: dict[str, Any], multimodal_mode: str = "source_only") -> AgentEngine:
        """Register an Agent Engine with structured_memory_configs."""
        mb_cfg = config.get("context_spec", {}).get("memory_bank_config", {})
        schema_map: dict[str, dict[str, Any]] = {}
        for group in mb_cfg.get("structured_memory_configs", []):
            for sc in group.get("schema_configs", []):
                schema_map[sc["id"]] = sc["memory_schema"]

        res_name = f"projects/cymbal-prod/locations/us-central1/reasoningEngines/re-{uuid.uuid4().hex[:6]}"
        engine = AgentEngine(
            api_resource=_ApiResource(name=res_name),
            schema_configs=schema_map,
            multimodal_mode=multimodal_mode,
        )
        self._engines[res_name] = engine
        return engine


class AgentEngineClient:
    """Offline stand-in for Vertex AI client.agent_engines + .memories APIs."""

    def __init__(self) -> None:
        self.agent_engines = _AgentEnginesResource()
