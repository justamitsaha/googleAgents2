"""Production security containment, REST PATCH hardening, platform limits, and defensive ops."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

MAX_AGENT_ID_LENGTH = 63
MAX_LIST_PAGE_SIZE = 100
_VALID_ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")


class InvalidArgumentError(ValueError):
    """Raised on platform limit violations or unsupported allowlist domains (INVALID_ARGUMENT)."""


class ContainmentError(PermissionError):
    """Raised when sandbox code attempts to reach an unmounted source."""


class OperationFailedError(RuntimeError):
    """Raised by the result accessor when an operation completes with an error."""


@dataclass(frozen=True)
class OperationHandle:
    """LRO wrapper exposing a defensive .result() accessor."""

    name: str
    done: bool
    _agent: HardenedAgent | None = None
    _error: str | None = None

    def result(self) -> HardenedAgent:
        """Return the completed agent or raise instead of returning a half-formed object."""
        if not self.done:
            raise RuntimeError(f"Operation '{self.name}' is not yet done.")
        if self._error is not None or self._agent is None:
            raise OperationFailedError(self._error or f"Operation '{self.name}' failed.")
        return self._agent


@dataclass
class HardenedAgent:
    """Stored agent definition with base_environment subject to REST PATCH updates."""

    id: str
    base_environment: dict[str, Any]


class SourceScopedReader:
    """Enforces per-source tokens: mounting bucket A provides zero path to bucket B."""

    def __init__(self, mounted_sources: list[dict[str, str]], backing_data: dict[str, dict[str, str]]) -> None:
        self._tokens_by_source = {
            src["source"]: f"downscoped-token:{src['source']}"
            for src in mounted_sources
            if src.get("type") == "gcs"
        }
        self._backing_data = backing_data

    def read(self, source_uri: str, key: str) -> tuple[str, str]:
        """Read from a mounted bucket using its dedicated source-scoped token."""
        token = self._tokens_by_source.get(source_uri)
        if not token:
            raise ContainmentError(
                f"Containment blocked read from '{source_uri}': no per-source token mounted."
            )
        bucket_files = self._backing_data.get(source_uri, {})
        if key not in bucket_files:
            raise FileNotFoundError(f"Object '{key}' not found in '{source_uri}'.")
        return bucket_files[key], token


class HardenedAgentService:
    """Models platform limits, REST-only PATCH hardening, and paginated list calls."""

    def __init__(self, allow_specific_domains: bool = False) -> None:
        self.allow_specific_domains = allow_specific_domains
        self._agents: dict[str, HardenedAgent] = {}

    def create_agent(self, agent_id: str, base_environment: dict[str, Any]) -> OperationHandle:
        """Validate identifier bounds and create the agent resource."""
        if not agent_id or len(agent_id) > MAX_AGENT_ID_LENGTH or not _VALID_ID_RE.match(agent_id):
            raise InvalidArgumentError(
                f"INVALID_ARGUMENT: agent_id '{agent_id}' violates max length {MAX_AGENT_ID_LENGTH} or format."
            )
        self._validate_network(base_environment.get("network", {}))
        agent = HardenedAgent(id=agent_id, base_environment=dict(base_environment))
        self._agents[agent_id] = agent
        return OperationHandle(name=f"operations/create-{agent_id}", done=True, _agent=agent)

    def _validate_network(self, network: dict[str, Any]) -> None:
        allowlist = network.get("allowlist", [])
        if not self.allow_specific_domains:
            for entry in allowlist:
                if entry.get("domain") != "*":
                    raise InvalidArgumentError(
                        "INVALID_ARGUMENT: current release accepts only {'domain': '*'} in network.allowlist; "
                        f"got {entry!r}."
                    )

    def patch_base_environment(
        self,
        agent_id: str,
        update_mask: str,
        patch_body: dict[str, Any],
    ) -> HardenedAgent:
        """REST-only PATCH updating base_environment (callers must resend existing sources)."""
        if agent_id not in self._agents:
            raise KeyError(f"Agent '{agent_id}' not found.")
        if update_mask != "base_environment":
            raise InvalidArgumentError(f"INVALID_ARGUMENT: unsupported update_mask '{update_mask}'.")

        new_env = dict(patch_body.get("base_environment", {}))
        self._validate_network(new_env.get("network", {}))
        self._agents[agent_id].base_environment = new_env
        return self._agents[agent_id]

    def list_agents(self, page_size: int = 50, page_token: str | None = None) -> dict[str, Any]:
        """List agents respecting platform page-size bounds."""
        if page_size < 1 or page_size > MAX_LIST_PAGE_SIZE:
            raise InvalidArgumentError(
                f"INVALID_ARGUMENT: page_size {page_size} must be between 1 and {MAX_LIST_PAGE_SIZE}."
            )
        ordered = sorted(self._agents.values(), key=lambda a: a.id)
        offset = int(page_token) if page_token is not None else 0
        page = ordered[offset : offset + page_size]
        next_offset = offset + page_size
        return {
            "agents": page,
            "next_page_token": str(next_offset) if next_offset < len(ordered) else None,
        }


@dataclass(frozen=True)
class AuditRecord:
    """Telemetry and decision-provenance log captured per production run."""

    run_id: str
    latency_ms: int
    usage: dict[str, int]
    tool_observations: tuple[dict[str, Any], ...]
    final_answer: str


def build_audit_record(
    run_id: str,
    steps: list[dict[str, Any]],
    usage: dict[str, int],
    latency_ms: int,
) -> AuditRecord:
    """Extract tool observations and final answer from parsed steps for auditability."""
    observations = tuple(
        {"tool": s["tool"], "observation": s["observation"]}
        for s in steps
        if s.get("type") == "function_result"
    )
    final_answer = ""
    for step in reversed(steps):
        if step.get("type") == "model_output" and step.get("text"):
            final_answer = str(step["text"])
            break

    return AuditRecord(
        run_id=run_id,
        latency_ms=latency_ms,
        usage=dict(usage),
        tool_observations=observations,
        final_answer=final_answer,
    )
