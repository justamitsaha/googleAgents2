"""Managed Sandbox security boundary and lifecycle reference implementation.

Demonstrates the infrastructure-first principles from:
2_Build with the Managed Agents API on Gemini Platform / 1_The need for an agent in a sandbox.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

SANDBOX_TTL_DAYS = 7


class SecurityBoundaryError(PermissionError):
    """Raised when an IAM, egress allowlist, or downscoped mount boundary is violated."""


@dataclass(frozen=True)
class SandboxPolicy:
    """Declarative security policy governing IAM, network egress, MCP scoping, and mounts."""

    interact_role: str
    manage_agent_role: str
    default_egress: str
    allowlist: tuple[str, ...]
    mcp_servers: tuple[dict[str, str], ...]
    mounts: tuple[dict[str, Any], ...]
    ttl_days: int = SANDBOX_TTL_DAYS
    ambient_credentials: bool = False

    @classmethod
    def from_file(cls, path: Path) -> SandboxPolicy:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            interact_role=raw["iam"]["interact_role"],
            manage_agent_role=raw["iam"]["manage_agent_role"],
            default_egress=raw["network"]["default_egress"],
            allowlist=tuple(raw["network"]["allowlist"]),
            mcp_servers=tuple(raw["mcp_servers"]),
            mounts=tuple(raw["mounts"]),
            ttl_days=int(raw["sandbox"]["ttl_days"]),
            ambient_credentials=bool(raw["sandbox"]["ambient_credentials"]),
        )


def authorize_iam(policy: SandboxPolicy, caller_role: str, action: str) -> None:
    """Enforce project IAM separation: user role interacts; admin role manages agents."""
    normalized_action = action.strip().lower()
    if normalized_action == "interact":
        allowed = {policy.interact_role, policy.manage_agent_role}
    elif normalized_action in {"create", "update", "delete"}:
        allowed = {policy.manage_agent_role}
    else:
        raise ValueError(f"Unsupported IAM action: {action}")

    if caller_role not in allowed:
        raise SecurityBoundaryError(
            f"Caller role '{caller_role}' lacks permission for '{normalized_action}' (requires {sorted(allowed)})."
        )


class EgressGuard:
    """Enforces closed-by-default network egress and endpoint-scoped MCP credentials."""

    def __init__(self, policy: SandboxPolicy, secret_resolver: Callable[[str], str]) -> None:
        self._policy = policy
        self._secret_resolver = secret_resolver
        self._mcp_by_endpoint = {srv["endpoint"]: srv for srv in policy.mcp_servers}

    def request(
        self,
        url: str,
        transport: Callable[[str, dict[str, str]], Any],
    ) -> Any:
        """Forward an outbound call only if allowlisted, attaching scoped MCP headers if matched."""
        if self._policy.default_egress == "deny" and url not in self._policy.allowlist:
            raise SecurityBoundaryError(f"Egress blocked by default-deny network allowlist: {url}")

        headers: dict[str, str] = {}
        mcp_cfg = self._mcp_by_endpoint.get(url)
        if mcp_cfg:
            token = self._secret_resolver(mcp_cfg["scoped_token_ref"])
            headers[mcp_cfg["auth_header"]] = f"Bearer {token}"

        return transport(url, headers)


class MountScopeGuard:
    """Enforces downscoped service-account read access for GCS and Skill Registry mounts."""

    def __init__(self, policy: SandboxPolicy) -> None:
        self._mounts_by_bucket = {m["bucket"]: m for m in policy.mounts}

    def read(self, bucket: str, object_path: str, reader: Callable[[str, str], str]) -> str:
        """Read from a mounted bucket only when object_path matches allowed_prefixes."""
        mount = self._mounts_by_bucket.get(bucket)
        if not mount:
            raise SecurityBoundaryError(f"Bucket '{bucket}' is not mounted in this sandbox.")

        prefixes = tuple(mount.get("allowed_prefixes", ()))
        if not any(object_path.startswith(prefix) for prefix in prefixes):
            raise SecurityBoundaryError(
                f"Object '{object_path}' outside downscoped prefixes {prefixes} for bucket '{bucket}'."
            )
        return reader(bucket, object_path)


@dataclass
class SandboxEnvironment:
    """Isolated Linux sandbox state with zero ambient credentials, 7-day TTL, and shared env_id."""

    env_id: str
    policy: SandboxPolicy
    files: dict[str, str] = field(default_factory=dict)
    installed_packages: list[str] = field(default_factory=list)
    ambient_env: dict[str, str] = field(default_factory=dict)
    last_interaction_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime = field(init=False)

    def __post_init__(self) -> None:
        if self.policy.ambient_credentials:
            raise ValueError("Managed sandbox policy must disable ambient credentials.")
        self.touch(self.last_interaction_at)

    def touch(self, now: datetime | None = None) -> datetime:
        """Reset the 7-day TTL timer on every interaction."""
        ts = now or datetime.now(timezone.utc)
        self.last_interaction_at = ts
        self.expires_at = ts + timedelta(days=self.policy.ttl_days)
        return self.expires_at

    def write_file(self, relative_path: str, content: str, now: datetime | None = None) -> None:
        self.touch(now)
        self.files[relative_path] = content

    def read_file(self, relative_path: str, now: datetime | None = None) -> str:
        self.touch(now)
        if relative_path not in self.files:
            raise FileNotFoundError(f"File '{relative_path}' not found in env_id '{self.env_id}'.")
        return self.files[relative_path]


class SandboxPool:
    """Tracks persistent sandbox environments keyed by env_id for multi-agent sharing."""

    def __init__(self, policy: SandboxPolicy) -> None:
        self._policy = policy
        self._envs: dict[str, SandboxEnvironment] = {}

    def get_or_create(self, env_id: str, now: datetime | None = None) -> SandboxEnvironment:
        if env_id not in self._envs:
            self._envs[env_id] = SandboxEnvironment(env_id=env_id, policy=self._policy)
        env = self._envs[env_id]
        env.touch(now)
        return env
