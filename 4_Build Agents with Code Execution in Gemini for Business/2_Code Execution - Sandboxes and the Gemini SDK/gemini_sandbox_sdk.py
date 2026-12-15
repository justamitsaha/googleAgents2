"""Stateful Code Execution sandbox lifecycle and Gemini SDK operations."""

from __future__ import annotations

import builtins
import csv
import io
import json
import math
import mimetypes
import statistics
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

MAX_TTL_DAYS = 14
DEFAULT_MACHINE_CONFIG = "MACHINE_CONFIG_DEFAULT_VCPU2_RAM1_5GIB"
VALID_MACHINE_CONFIGS = {
    DEFAULT_MACHINE_CONFIG,
    "MACHINE_CONFIG_VCPU4_RAM4GIB",
}
VALID_LANGUAGES = {"LANGUAGE_PYTHON", "LANGUAGE_JAVASCRIPT"}

_ALLOWED_MODULES = {
    "math": math,
    "statistics": statistics,
    "json": json,
    "csv": csv,
}

_SAFE_BUILTINS = {
    "abs": builtins.abs,
    "all": builtins.all,
    "any": builtins.any,
    "bool": builtins.bool,
    "dict": builtins.dict,
    "enumerate": builtins.enumerate,
    "float": builtins.float,
    "int": builtins.int,
    "len": builtins.len,
    "list": builtins.list,
    "max": builtins.max,
    "min": builtins.min,
    "print": builtins.print,
    "range": builtins.range,
    "round": builtins.round,
    "set": builtins.set,
    "sorted": builtins.sorted,
    "str": builtins.str,
    "sum": builtins.sum,
    "tuple": builtins.tuple,
    "zip": builtins.zip,
    "Exception": builtins.Exception,
    "ValueError": builtins.ValueError,
}


@dataclass(frozen=True)
class CreateAgentEngineSandboxConfig:
    """Mirrors `types.CreateAgentEngineSandboxConfig(display_name=...)`."""

    display_name: str


@dataclass(frozen=True)
class ChunkMetadata:
    """Metadata attached to generated file chunks."""

    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    """Output chunk returned in `ExecuteCodeResponse.outputs`."""

    data: bytes
    mime_type: str
    metadata: ChunkMetadata | None = None


@dataclass(frozen=True)
class ExecuteCodeResponse:
    """Response from `client.agent_engines.sandboxes.execute_code(...)`."""

    outputs: list[Chunk]


@dataclass(frozen=True)
class SandboxInfo:
    """Resource metadata returned by create/get/list."""

    name: str
    display_name: str
    code_language: str
    machine_config: str
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class SandboxOperation:
    """Operation handle wrapping `.response.name`."""

    response: SandboxInfo


@dataclass(frozen=True)
class ApiResourceRef:
    name: str


@dataclass(frozen=True)
class AgentEngineResource:
    """Parent Agent Engine resource returned by `client.agent_engines.create()`."""

    api_resource: ApiResourceRef


class _SandboxFileBuffer(io.BytesIO):
    """In-memory file handle for binary/text reads and writes inside a single sandbox."""

    def __init__(self, store: dict[str, bytes], name: str, mode: str) -> None:
        self._store = store
        self._name = name
        self._mode = mode
        self._is_write = "w" in mode or "a" in mode
        if "r" in mode and name not in store:
            raise FileNotFoundError(f"File '{name}' not found in sandbox.")
        initial = store.get(name, b"") if ("r" in mode or "a" in mode) else b""
        super().__init__(initial)
        if "a" in mode:
            self.seek(0, io.SEEK_END)

    def close(self) -> None:
        if self._is_write and not self.closed:
            self._store[self._name] = self.getvalue()
        super().close()


class _SandboxTextHandle(io.StringIO):
    """Text file handle flushing UTF-8 writes back to the sandbox bytes store."""

    def __init__(self, store: dict[str, bytes], name: str, mode: str) -> None:
        self._store = store
        self._name = name
        self._is_write = "w" in mode or "a" in mode
        if "r" in mode and name not in store:
            raise FileNotFoundError(f"File '{name}' not found in sandbox.")
        initial = store.get(name, b"").decode("utf-8") if ("r" in mode or "a" in mode) else ""
        super().__init__(initial)
        if "a" in mode:
            self.seek(0, io.SEEK_END)

    def close(self) -> None:
        if self._is_write and not self.closed:
            self._store[self._name] = self.getvalue().encode("utf-8")
        super().close()


class _StatefulSandboxInstance:
    """Internal stateful sandbox holding persistent memory namespace and working directory."""

    def __init__(self, info: SandboxInfo) -> None:
        self.info = info
        self.files: dict[str, bytes] = {}
        self.namespace: dict[str, Any] = {}

    def refresh_ttl(self, now: datetime) -> None:
        self.info = SandboxInfo(
            name=self.info.name,
            display_name=self.info.display_name,
            code_language=self.info.code_language,
            machine_config=self.info.machine_config,
            created_at=self.info.created_at,
            expires_at=now + timedelta(days=MAX_TTL_DAYS),
        )


def parse_sandbox_outputs(outputs: list[Chunk]) -> dict[str, Any]:
    """Decode Lesson 2 `response.outputs` chunks into stdout, stderr, and generated files."""
    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    files: dict[str, bytes] = {}

    for output in outputs:
        if output.mime_type == "application/json" and output.metadata is None:
            payload = json.loads(output.data.decode("utf-8"))
            if payload.get("msg_out"):
                stdout_parts.append(str(payload["msg_out"]))
            if payload.get("msg_err"):
                stderr_parts.append(str(payload["msg_err"]))
        elif output.metadata and output.metadata.attributes:
            file_name = output.metadata.attributes.get("file_name")
            if isinstance(file_name, bytes):
                file_name = file_name.decode("utf-8")
            if file_name:
                files[str(file_name)] = output.data

    return {
        "stdout": "\n".join(stdout_parts).strip(),
        "stderr": "\n".join(stderr_parts).strip(),
        "files": files,
    }


class SandboxesNamespace:
    """Implements the five `client.agent_engines.sandboxes` lifecycle & execution operations."""

    def __init__(self, engines_owner: AgentEnginesNamespace) -> None:
        self._engines_owner = engines_owner
        self._sandboxes: dict[str, _StatefulSandboxInstance] = {}

    def create(
        self,
        *,
        name: str,
        config: CreateAgentEngineSandboxConfig,
        spec: dict[str, Any],
        now: datetime | None = None,
    ) -> SandboxOperation:
        if name not in self._engines_owner._engines:
            raise KeyError(f"Parent Agent Engine '{name}' not found.")

        env_spec = spec.get("code_execution_environment", {})
        lang = env_spec.get("code_language", "LANGUAGE_PYTHON")
        machine = env_spec.get("machine_config", DEFAULT_MACHINE_CONFIG)
        if lang not in VALID_LANGUAGES:
            raise ValueError(f"Unsupported code_language '{lang}'.")
        if machine not in VALID_MACHINE_CONFIGS:
            raise ValueError(f"Unsupported machine_config '{machine}'.")

        ts = now or datetime.now(timezone.utc)
        sbx_id = f"sbx-{uuid.uuid4().hex[:8]}"
        resource_name = f"{name}/sandboxes/{sbx_id}"
        info = SandboxInfo(
            name=resource_name,
            display_name=config.display_name,
            code_language=lang,
            machine_config=machine,
            created_at=ts,
            expires_at=ts + timedelta(days=MAX_TTL_DAYS),
        )
        self._sandboxes[resource_name] = _StatefulSandboxInstance(info=info)
        return SandboxOperation(response=info)

    def get(self, *, name: str) -> SandboxInfo:
        if name not in self._sandboxes:
            raise KeyError(f"Sandbox '{name}' not found.")
        return self._sandboxes[name].info

    def list(self, *, name: str) -> list[SandboxInfo]:
        prefix = f"{name}/sandboxes/"
        return [sbx.info for sbx_name, sbx in self._sandboxes.items() if sbx_name.startswith(prefix)]

    def delete(self, *, name: str) -> None:
        if name not in self._sandboxes:
            raise KeyError(f"Sandbox '{name}' not found.")
        del self._sandboxes[name]

    def execute_code(
        self,
        *,
        name: str,
        input_data: dict[str, Any],
        now: datetime | None = None,
    ) -> ExecuteCodeResponse:
        if name not in self._sandboxes:
            raise KeyError(f"Sandbox '{name}' not found.")

        sbx = self._sandboxes[name]
        sbx.refresh_ttl(now or datetime.now(timezone.utc))

        before_files = dict(sbx.files)
        for f_spec in input_data.get("files", []):
            content = f_spec["content"]
            if not isinstance(content, (bytes, bytearray)):
                raise TypeError("input_data['files'] content must be bytes.")
            sbx.files[str(f_spec["name"])] = bytes(content)

        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()

        def _guarded_import(mod_name: str, *_args: Any, **_kwargs: Any) -> Any:
            if mod_name in _ALLOWED_MODULES:
                return _ALLOWED_MODULES[mod_name]
            raise PermissionError(f"Module '{mod_name}' blocked by fixed sandbox library policy.")

        def _sandbox_open(path: str, mode: str = "r", *_args: Any, **_kwargs: Any) -> Any:
            if "b" in mode:
                return _SandboxFileBuffer(sbx.files, path, mode)
            return _SandboxTextHandle(sbx.files, path, mode)

        def _sandbox_print(*args: Any, **kwargs: Any) -> None:
            kwargs.setdefault("file", stdout_buf)
            builtins.print(*args, **kwargs)

        if "__builtins__" not in sbx.namespace:
            sbx.namespace["__builtins__"] = {
                **_SAFE_BUILTINS,
                "__import__": _guarded_import,
                "open": _sandbox_open,
                "print": _sandbox_print,
            }
        else:
            sbx.namespace["__builtins__"]["open"] = _sandbox_open
            sbx.namespace["__builtins__"]["print"] = _sandbox_print

        code = str(input_data.get("code", ""))
        try:
            exec(compile(code, f"<{name}>", "exec"), sbx.namespace, sbx.namespace)
        except Exception:
            stderr_buf.write(traceback.format_exc())

        outputs: list[Chunk] = []
        msg_payload = {"msg_out": stdout_buf.getvalue().rstrip("\n"), "msg_err": stderr_buf.getvalue().rstrip("\n")}
        outputs.append(Chunk(data=json.dumps(msg_payload).encode("utf-8"), mime_type="application/json", metadata=None))

        staged_names = {str(f["name"]) for f in input_data.get("files", [])}
        for fname, raw_bytes in sbx.files.items():
            if fname in staged_names:
                continue
            if before_files.get(fname) != raw_bytes:
                guessed_mime, _ = mimetypes.guess_type(fname)
                outputs.append(
                    Chunk(
                        data=raw_bytes,
                        mime_type=guessed_mime or "application/octet-stream",
                        metadata=ChunkMetadata(attributes={"file_name": fname.encode("utf-8")}),
                    )
                )

        return ExecuteCodeResponse(outputs=outputs)


class AgentEnginesNamespace:
    """Manages parent Agent Engines and owns `.sandboxes`."""

    def __init__(self) -> None:
        self._engines: dict[str, AgentEngineResource] = {}
        self.sandboxes = SandboxesNamespace(self)

    def create(self, project: str = "demo-project", location: str = "us-central1") -> AgentEngineResource:
        engine_id = str(int(uuid.uuid4().int % 10_000_000_000))
        res = AgentEngineResource(
            api_resource=ApiResourceRef(
                name=f"projects/{project}/locations/{location}/reasoningEngines/{engine_id}"
            )
        )
        self._engines[res.api_resource.name] = res
        return res

    def delete(self, *, name: str, force: bool = False) -> None:
        """Delete an Agent Engine; requires force=True if active sandboxes remain."""
        if name not in self._engines:
            raise KeyError(f"Agent Engine '{name}' not found.")
        owned = self.sandboxes.list(name=name)
        if owned and not force:
            raise RuntimeError(
                f"Agent Engine '{name}' still owns {len(owned)} active sandbox(es); pass force=True to cascade delete."
            )
        for sbx in owned:
            self.sandboxes.delete(name=sbx.name)
        del self._engines[name]


class GeminiSdkClient:
    """Top-level SDK client facade mirroring `client.agent_engines.sandboxes`."""

    def __init__(self) -> None:
        self.agent_engines = AgentEnginesNamespace()
