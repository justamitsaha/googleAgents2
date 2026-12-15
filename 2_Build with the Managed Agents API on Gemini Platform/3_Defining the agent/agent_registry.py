"""Control-plane agent definition, LRO polling, lazy remote sandbox, and P4SA mount logic."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

VALID_SOURCE_TYPES = {"gcs", "skill"}
DEFAULT_DATA_TARGET = "/.agent/data"


@dataclass(frozen=True)
class SourceMount:
    """Mount entry inside base_environment.sources (only 'gcs' or 'skill' allowed)."""

    type: str
    source: str
    target: str = DEFAULT_DATA_TARGET

    def __post_init__(self) -> None:
        if self.type not in VALID_SOURCE_TYPES:
            raise ValueError(
                f"Invalid source type '{self.type}'. Only {sorted(VALID_SOURCE_TYPES)} are valid."
            )
        if not self.source or not self.target:
            raise ValueError("Mount source and target must be non-empty.")


@dataclass(frozen=True)
class BaseEnvironment:
    """Sandbox runtime template attached to an agent definition."""

    type: str = "remote"
    sources: tuple[SourceMount, ...] = ()
    network_allowlist: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> BaseEnvironment:
        sources = tuple(
            SourceMount(type=s["type"], source=s["source"], target=s.get("target", DEFAULT_DATA_TARGET))
            for s in raw.get("sources", [])
        )
        allowlist = tuple(item["domain"] for item in raw.get("network", {}).get("allowlist", []))
        env_type = raw.get("type", "remote")
        if env_type != "remote":
            raise ValueError(f"Unsupported base_environment type: {env_type}")
        return cls(type=env_type, sources=sources, network_allowlist=allowlist)


@dataclass
class AgentResource:
    """Permanent control-plane resource representing an agent definition."""

    id: str
    base_agent: str
    system_instruction: str
    description: str = ""
    tools: tuple[str, ...] = ()
    base_environment: BaseEnvironment = field(default_factory=BaseEnvironment)


@dataclass
class RestOperation:
    """REST Long-Running Operation handle (may finish done=True with an error)."""

    name: str
    done: bool = False
    error: str | None = None
    result: AgentResource | None = None


class P4SABucketStore:
    """Simulates GCS buckets where platform reads occur as the per-project service account (P4SA)."""

    def __init__(self, service_account_email: str) -> None:
        self.service_account_email = service_account_email
        self._buckets: dict[str, dict[str, str]] = {}
        self._p4sa_readers: set[str] = set()

    def put_object(self, bucket_uri: str, key: str, content: str) -> None:
        self._buckets.setdefault(bucket_uri, {})[key] = content

    def grant_p4sa_read(self, bucket_uri: str) -> None:
        """Grant the platform P4SA read access on the bucket."""
        self._p4sa_readers.add(bucket_uri)

    def read_as_p4sa(self, bucket_uri: str, key: str) -> str:
        """Read an object as P4SA; missing P4SA access surfaces as 'not found' at runtime."""
        if bucket_uri not in self._p4sa_readers or bucket_uri not in self._buckets:
            raise FileNotFoundError(f"not found: {bucket_uri}/{key}")
        if key not in self._buckets[bucket_uri]:
            raise FileNotFoundError(f"not found: {bucket_uri}/{key}")
        return self._buckets[bucket_uri][key]


class LazySandbox:
    """Remote Linux sandbox provisioned lazily on first interaction."""

    def __init__(self, agent: AgentResource, bucket_store: P4SABucketStore) -> None:
        self.agent_id = agent.id
        self.network_allowlist = agent.base_environment.network_allowlist
        self._sources = agent.base_environment.sources
        self._bucket_store = bucket_store

    def read_file(self, sandbox_path: str) -> str:
        """Read a mounted file inside the sandbox using the P4SA identity."""
        for mount in self._sources:
            prefix = mount.target.rstrip("/") + "/"
            if sandbox_path.startswith(prefix):
                rel_key = sandbox_path[len(prefix) :]
                if mount.type == "gcs":
                    return self._bucket_store.read_as_p4sa(mount.source, rel_key)
                return f"skill-content:{mount.source}/{rel_key}"
        raise FileNotFoundError(f"not found: {sandbox_path}")


class AgentPlatform:
    """Manages control-plane agent resources, LRO polling, and lazy runtime sandboxes."""

    def __init__(self, bucket_store: P4SABucketStore) -> None:
        self._bucket_store = bucket_store
        self._agents: dict[str, AgentResource] = {}
        self._sandboxes: dict[str, LazySandbox] = {}
        self._pending_ops: dict[str, tuple[int, AgentResource | None, str | None]] = {}
        self._completed_ops: dict[str, RestOperation] = {}

    def create_rest(
        self,
        id: str,
        base_agent: str,
        system_instruction: str,
        description: str = "",
        tools: list[str] | tuple[str, ...] = (),
        base_environment: BaseEnvironment | dict[str, Any] | None = None,
        polls_required: int = 1,
        inject_error: str | None = None,
    ) -> RestOperation:
        """Start agent creation over REST, returning an LRO handle (no sandbox created yet)."""
        env = (
            BaseEnvironment.from_dict(base_environment)
            if isinstance(base_environment, dict)
            else (base_environment or BaseEnvironment())
        )
        op_name = f"operations/{uuid.uuid4().hex[:8]}"

        if id in self._agents and inject_error is None:
            inject_error = f"Agent '{id}' already exists."

        resource = AgentResource(
            id=id,
            base_agent=base_agent,
            system_instruction=system_instruction,
            description=description,
            tools=tuple(tools),
            base_environment=env,
        )
        if polls_required <= 0:
            return self._finalize_op(op_name, resource, inject_error)

        self._pending_ops[op_name] = (polls_required, resource, inject_error)
        return RestOperation(name=op_name, done=False)

    def poll_operation(self, op_name: str) -> RestOperation:
        """Poll a REST LRO; callers must inspect operation.error even when done=True."""
        if op_name in self._completed_ops:
            return self._completed_ops[op_name]
        if op_name not in self._pending_ops:
            raise KeyError(f"Unknown operation: {op_name}")

        remaining, resource, err = self._pending_ops[op_name]
        remaining -= 1
        if remaining > 0:
            self._pending_ops[op_name] = (remaining, resource, err)
            return RestOperation(name=op_name, done=False)

        self._pending_ops.pop(op_name)
        return self._finalize_op(op_name, resource, err)

    def _finalize_op(
        self,
        op_name: str,
        resource: AgentResource | None,
        err: str | None,
    ) -> RestOperation:
        if err:
            op = RestOperation(name=op_name, done=True, error=err, result=None)
        else:
            assert resource is not None
            self._agents[resource.id] = resource
            op = RestOperation(name=op_name, done=True, error=None, result=resource)
        self._completed_ops[op_name] = op
        return op

    def create_sdk(self, **kwargs: Any) -> AgentResource:
        """SDK helper: auto-polls the LRO, checks for errors, and returns the AgentResource."""
        op = self.create_rest(**kwargs)
        while not op.done:
            op = self.poll_operation(op.name)
        if op.error:
            raise RuntimeError(f"Agent creation failed: {op.error}")
        assert op.result is not None
        return op.result

    def get(self, agent_id: str) -> AgentResource:
        if agent_id not in self._agents:
            raise KeyError(f"Agent '{agent_id}' not found.")
        return self._agents[agent_id]

    def list(self) -> list[AgentResource]:
        return list(self._agents.values())

    def update(self, agent_id: str, **updates: Any) -> AgentResource:
        """Update mutable fields; rejects attempts to mutate immutable `id`."""
        if "id" in updates and updates["id"] != agent_id:
            raise ValueError("Agent 'id' is immutable and cannot be changed after creation.")

        agent = self.get(agent_id)
        for field_name in ("base_agent", "description", "system_instruction"):
            if field_name in updates:
                setattr(agent, field_name, updates[field_name])
        if "tools" in updates:
            agent.tools = tuple(updates["tools"])
        if "base_environment" in updates:
            env = updates["base_environment"]
            agent.base_environment = BaseEnvironment.from_dict(env) if isinstance(env, dict) else env
        return agent

    def delete(self, agent_id: str) -> None:
        if agent_id not in self._agents:
            raise KeyError(f"Agent '{agent_id}' not found.")
        del self._agents[agent_id]
        self._sandboxes.pop(agent_id, None)

    def is_sandbox_provisioned(self, agent_id: str) -> bool:
        return agent_id in self._sandboxes

    def start_interaction(self, agent_id: str) -> LazySandbox:
        """Lazily provision the remote sandbox on first interaction and return it."""
        agent = self.get(agent_id)
        if agent_id not in self._sandboxes:
            self._sandboxes[agent_id] = LazySandbox(agent, self._bucket_store)
        return self._sandboxes[agent_id]
