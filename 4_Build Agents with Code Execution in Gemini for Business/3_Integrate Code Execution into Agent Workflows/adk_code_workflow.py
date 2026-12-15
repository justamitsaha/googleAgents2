"""ADK code-execution executors, async Runner wiring, and sandbox cleanup lifecycle."""

from __future__ import annotations

import builtins
import contextlib
import io
import json
import math
import re
import statistics
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Callable

REQUIRED_SANDBOX_REGION = "us-central1"
_SANDBOX_RESOURCE_RE = re.compile(
    r"^projects/([^/]+)/locations/([^/]+)/reasoningEngines/([^/]+)/(?:codeSessions|sandboxes)/([^/]+)$"
)

_ALLOWED_SANDBOX_MODULES = {
    "math": math,
    "statistics": statistics,
    "json": json,
}
_SAFE_BUILTINS = {
    "abs": builtins.abs,
    "bool": builtins.bool,
    "dict": builtins.dict,
    "float": builtins.float,
    "int": builtins.int,
    "len": builtins.len,
    "list": builtins.list,
    "max": builtins.max,
    "min": builtins.min,
    "print": builtins.print,
    "range": builtins.range,
    "round": builtins.round,
    "sorted": builtins.sorted,
    "str": builtins.str,
    "sum": builtins.sum,
    "tuple": builtins.tuple,
}


@dataclass
class SandboxRecord:
    """Managed sandbox backing store keyed by resource name."""

    resource_name: str
    region: str
    last_active_at: datetime
    namespace: dict[str, Any] = field(default_factory=dict)


class SandboxBackendRegistry:
    """Tracks provisioned sandboxes and supports explicit delete & periodic idle sweeps."""

    def __init__(self) -> None:
        self._sandboxes: dict[str, SandboxRecord] = {}

    def create_sandbox(
        self,
        *,
        project: str,
        location: str,
        engine_id: str,
        session_id: str,
        now: datetime | None = None,
    ) -> str:
        name = f"projects/{project}/locations/{location}/reasoningEngines/{engine_id}/codeSessions/{session_id}"
        self._sandboxes[name] = SandboxRecord(
            resource_name=name,
            region=location,
            last_active_at=now or datetime.now(timezone.utc),
        )
        return name

    def get(self, name: str) -> SandboxRecord:
        if name not in self._sandboxes:
            raise KeyError(f"Sandbox '{name}' not found or already deleted.")
        return self._sandboxes[name]

    def delete(self, name: str) -> None:
        if name not in self._sandboxes:
            raise KeyError(f"Sandbox '{name}' not found.")
        del self._sandboxes[name]

    def list_sandboxes(self) -> list[str]:
        return sorted(self._sandboxes.keys())

    def sweep_idle(self, now: datetime, idle_timeout: timedelta) -> list[str]:
        """Delete sandboxes idle longer than `idle_timeout` to control billing."""
        stale = [
            name
            for name, rec in self._sandboxes.items()
            if (now - rec.last_active_at) > idle_timeout
        ]
        for name in stale:
            del self._sandboxes[name]
        return stale


def _exec_in_namespace(
    code: str,
    namespace: dict[str, Any],
    *,
    isolated: bool,
) -> dict[str, Any]:
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()

    def _sandbox_print(*args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("file", stdout_buf)
        builtins.print(*args, **kwargs)

    if isolated:
        def _guarded_import(mod_name: str, *_args: Any, **_kwargs: Any) -> Any:
            if mod_name in _ALLOWED_SANDBOX_MODULES:
                return _ALLOWED_SANDBOX_MODULES[mod_name]
            raise PermissionError(f"Import '{mod_name}' blocked in isolated sandbox.")

        namespace.setdefault("__builtins__", {**_SAFE_BUILTINS, "__import__": _guarded_import})
        namespace["__builtins__"]["print"] = _sandbox_print

    try:
        if isolated:
            exec(compile(code, "<sandbox>", "exec"), namespace, namespace)
        else:
            with contextlib.redirect_stdout(stdout_buf):
                exec(compile(code, "<builtin-in-process>", "exec"), namespace, namespace)
    except Exception:
        stderr_buf.write(traceback.format_exc())

    return {
        "stdout": stdout_buf.getvalue().strip(),
        "stderr": stderr_buf.getvalue().strip(),
        "ok": stderr_buf.tell() == 0,
    }


class AgentEngineSandboxCodeExecutor:
    """Production ADK executor: isolated, stateful across turns, requires `us-central1`."""

    def __init__(self, sandbox_resource_name: str, registry: SandboxBackendRegistry) -> None:
        match = _SANDBOX_RESOURCE_RE.match(sandbox_resource_name)
        if not match:
            raise ValueError(f"Invalid sandbox_resource_name format: {sandbox_resource_name}")
        _project, region, _engine_id, _sess_id = match.groups()
        if region != REQUIRED_SANDBOX_REGION:
            raise ValueError(
                f"AgentEngineSandboxCodeExecutor requires region '{REQUIRED_SANDBOX_REGION}'; "
                f"got '{region}'."
            )
        self.sandbox_resource_name = sandbox_resource_name
        self._registry = registry

    def execute_code(self, code: str, now: datetime | None = None) -> dict[str, Any]:
        record = self._registry.get(self.sandbox_resource_name)
        record.last_active_at = now or datetime.now(timezone.utc)
        return _exec_in_namespace(code, record.namespace, isolated=True)


class BuiltInCodeExecutor:
    """Prototyping executor: runs in-process without isolation and without cross-turn state."""

    def execute_code(self, code: str, now: datetime | None = None) -> dict[str, Any]:
        ephemeral_namespace: dict[str, Any] = {}
        return _exec_in_namespace(code, ephemeral_namespace, isolated=False)


@dataclass(frozen=True)
class Part:
    text: str


@dataclass(frozen=True)
class Content:
    role: str
    parts: list[Part]


@dataclass(frozen=True)
class RunnerEvent:
    """Event yielded by Runner.run_async."""

    kind: str
    content: Content | None = None
    execution_result: dict[str, Any] | None = None

    def is_final_response(self) -> bool:
        return self.kind == "final_response"


class InMemorySessionService:
    """Tracks multi-turn dialogue state per (app_name, user_id, session_id)."""

    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str, str], list[Content]] = {}

    async def create_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        self._sessions.setdefault((app_name, user_id, session_id), [])

    def get_history(self, app_name: str, user_id: str, session_id: str) -> list[Content]:
        key = (app_name, user_id, session_id)
        if key not in self._sessions:
            raise KeyError(f"Session {key} not created.")
        return self._sessions[key]


class InMemoryArtifactService:
    """In-memory artifact store for dev/test."""

    def __init__(self) -> None:
        self.artifacts: dict[str, bytes] = {}


class InMemoryMemoryService:
    """In-memory recall store for dev/test (swap for Agent Memory Bank in production)."""

    def __init__(self) -> None:
        self.memories: list[str] = []


PlannerFn = Callable[[str, list[Content]], dict[str, Any]]


@dataclass
class LlmAgent:
    """Core ADK agent configured with a code_executor."""

    name: str
    model: str
    description: str
    instruction: str
    code_executor: AgentEngineSandboxCodeExecutor | BuiltInCodeExecutor
    planner_fn: PlannerFn


class Runner:
    """Async ADK Runner wiring agent, session, artifact, and memory services."""

    def __init__(
        self,
        *,
        agent: LlmAgent,
        app_name: str,
        session_service: InMemorySessionService,
        artifact_service: InMemoryArtifactService,
        memory_service: InMemoryMemoryService,
    ) -> None:
        self.agent = agent
        self.app_name = app_name
        self.session_service = session_service
        self.artifact_service = artifact_service
        self.memory_service = memory_service

    async def run_async(
        self,
        *,
        user_id: str,
        session_id: str,
        new_message: Content,
    ) -> AsyncIterator[RunnerEvent]:
        history = self.session_service.get_history(self.app_name, user_id, session_id)
        history.append(new_message)
        user_text = new_message.parts[0].text

        plan = self.agent.planner_fn(user_text, history)
        if plan.get("raise_error"):
            raise RuntimeError(str(plan["raise_error"]))

        if "code" in plan:
            yield RunnerEvent(
                kind="code_generated",
                content=Content(role="model", parts=[Part(text=plan["code"])]),
            )
            exec_res = self.agent.code_executor.execute_code(plan["code"])
            yield RunnerEvent(kind="code_result", execution_result=exec_res)
            final_text = plan["synthesize"](exec_res)
        else:
            final_text = str(plan["text"])

        final_content = Content(role="model", parts=[Part(text=final_text)])
        history.append(final_content)
        yield RunnerEvent(kind="final_response", content=final_content)
