"""Trust boundary between Trusted Agent Runtime and Isolated Agent Sandbox."""

from __future__ import annotations

import builtins
import csv
import io
import json
import math
import statistics
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

MAX_SANDBOX_TTL_DAYS = 14
VALID_SANDBOX_MODES = ("code_execution", "computer_use")

# Subset representing the fixed pre-installed library set (125+ packages in production; no pip install).
_ALLOWED_SANDBOX_MODULES = {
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


class SandboxSecurityError(PermissionError):
    """Raised when generated code attempts to breach the sandbox isolation boundary."""


class _VirtualFileHandle(io.StringIO):
    """In-memory file buffer flushing writes back to the owning sandbox's isolated filesystem."""

    def __init__(self, store: dict[str, str], path: str, mode: str) -> None:
        self._store = store
        self._path = path
        self._writable = "w" in mode or "a" in mode
        initial = ""
        if "r" in mode or "a" in mode:
            if path not in store and "r" in mode:
                raise FileNotFoundError(f"Sandbox file not found: {path}")
            initial = store.get(path, "")
        super().__init__(initial)
        if "a" in mode:
            self.seek(0, io.SEEK_END)

    def close(self) -> None:
        if self._writable and not self.closed:
            self._store[self._path] = self.getvalue()
        super().close()


class AgentSandbox:
    """Short-lived, isolated execution environment owned by an AgentEngine."""

    def __init__(
        self,
        sandbox_id: str,
        engine_id: str,
        mode: Literal["code_execution", "computer_use"],
        owner_id: str,
        created_at: datetime,
    ) -> None:
        if mode not in VALID_SANDBOX_MODES:
            raise ValueError(f"Unsupported sandbox mode '{mode}'. Expected one of {VALID_SANDBOX_MODES}.")
        self.sandbox_id = sandbox_id
        self.engine_id = engine_id
        self.mode = mode
        self.owner_id = owner_id
        self.created_at = created_at
        self.expires_at = created_at + timedelta(days=MAX_SANDBOX_TTL_DAYS)
        self._files: dict[str, str] = {}

    def write_file(self, path: str, content: str) -> None:
        self._files[path] = content

    def read_file(self, path: str) -> str:
        if path not in self._files:
            raise FileNotFoundError(f"'{path}' does not exist in sandbox '{self.sandbox_id}'.")
        return self._files[path]

    def list_files(self) -> list[str]:
        return sorted(self._files.keys())

    def execute_python(self, code: str) -> dict[str, Any]:
        """Run untrusted model-generated Python inside the isolated sandbox namespace."""
        if self.mode != "code_execution":
            raise ValueError("execute_python requires mode='code_execution'.")

        if "pip install" in code or "npm install" in code:
            raise SandboxSecurityError(
                "Package installation is blocked: sandbox library set is fixed at 125+ pre-installed packages."
            )

        stdout_buf = io.StringIO()

        def _guarded_import(name: str, *_args: Any, **_kwargs: Any) -> Any:
            if name in _ALLOWED_SANDBOX_MODULES:
                return _ALLOWED_SANDBOX_MODULES[name]
            raise SandboxSecurityError(
                f"Import '{name}' blocked by sandbox isolation (no host env, network, or package install)."
            )

        def _sandbox_open(path: str, mode: str = "r", *_args: Any, **_kwargs: Any) -> _VirtualFileHandle:
            return _VirtualFileHandle(self._files, path, mode)

        def _sandbox_print(*args: Any, **kwargs: Any) -> None:
            kwargs.setdefault("file", stdout_buf)
            builtins.print(*args, **kwargs)

        restricted_builtins = {
            **_SAFE_BUILTINS,
            "__import__": _guarded_import,
            "open": _sandbox_open,
            "print": _sandbox_print,
        }
        sandbox_globals: dict[str, Any] = {"__builtins__": restricted_builtins}

        try:
            exec(compile(code, f"<sandbox:{self.sandbox_id}>", "exec"), sandbox_globals, sandbox_globals)
        except SandboxSecurityError:
            raise
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "stdout": stdout_buf.getvalue()}

        return {
            "ok": True,
            "stdout": stdout_buf.getvalue().strip(),
            "result": sandbox_globals.get("RESULT"),
            "files": self.list_files(),
        }


class AgentEngine:
    """Top-level container resource that owns sandboxes across their <=14-day lifecycle."""

    def __init__(self, engine_id: str) -> None:
        self.engine_id = engine_id
        self._sandboxes: dict[str, AgentSandbox] = {}

    def provision_sandbox(
        self,
        *,
        mode: Literal["code_execution", "computer_use"] = "code_execution",
        owner_id: str = "default",
        now: datetime | None = None,
    ) -> AgentSandbox:
        ts = now or datetime.now(timezone.utc)
        sbx_id = f"sbx-{uuid.uuid4().hex[:8]}"
        sbx = AgentSandbox(
            sandbox_id=sbx_id,
            engine_id=self.engine_id,
            mode=mode,
            owner_id=owner_id,
            created_at=ts,
        )
        self._sandboxes[sbx_id] = sbx
        return sbx

    def cleanup_expired(self, now: datetime) -> list[str]:
        """Remove sandboxes older than the 14-day TTL."""
        expired = [sid for sid, sbx in self._sandboxes.items() if now >= sbx.expires_at]
        for sid in expired:
            del self._sandboxes[sid]
        return expired

    def get_sandbox(self, sandbox_id: str) -> AgentSandbox:
        if sandbox_id not in self._sandboxes:
            raise KeyError(f"Sandbox '{sandbox_id}' does not exist or was cleaned up.")
        return self._sandboxes[sandbox_id]


@dataclass
class TrustedAgentRuntime:
    """Trusted production environment holding reviewed logic, Memory Bank, Sessions, and secrets."""

    engine: AgentEngine
    runtime_secrets: dict[str, str] = field(default_factory=dict)
    memory_bank: list[str] = field(default_factory=list)
    sessions: dict[str, list[str]] = field(default_factory=dict)

    def run_generated_analysis(
        self,
        *,
        session_id: str,
        owner_id: str,
        input_files: dict[str, str],
        generated_code: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Spawn an isolated sandbox for untrusted generated code without exposing runtime secrets."""
        sandbox = self.engine.provision_sandbox(mode="code_execution", owner_id=owner_id, now=now)
        for path, content in input_files.items():
            sandbox.write_file(path, content)

        outcome = sandbox.execute_python(generated_code)
        self.sessions.setdefault(session_id, []).append(f"Executed sandbox {sandbox.sandbox_id}: ok={outcome['ok']}")
        return {"sandbox_id": sandbox.sandbox_id, **outcome}
