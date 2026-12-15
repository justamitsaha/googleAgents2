"""Tools validation (built-in, MCP, local) and regional Skill Registry implementation."""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

ALWAYS_ON_TOOLS = ("code_execution", "filesystem")
OPT_IN_BUILTIN_TOOLS = ("google_search", "web_fetch")
FORBIDDEN_DURABLE_MCP_KEYS = {"token", "auth_token", "headers", "authorization", "api_key"}


def validate_tools_config(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate durable tool declarations; reject expiring auth tokens inside mcp_server entries."""
    validated: list[dict[str, Any]] = []
    for entry in tools:
        tool_type = entry.get("type")
        if tool_type == "mcp_server":
            bad_keys = FORBIDDEN_DURABLE_MCP_KEYS.intersection(entry.keys())
            if bad_keys:
                raise ValueError(
                    f"mcp_server '{entry.get('name')}' must not store auth fields {sorted(bad_keys)} "
                    "in the durable definition; pass fresh tokens at interaction runtime."
                )
            if not entry.get("name") or not entry.get("url"):
                raise ValueError("mcp_server requires 'name' and 'url'.")
        elif tool_type not in (*ALWAYS_ON_TOOLS, *OPT_IN_BUILTIN_TOOLS, "local_function"):
            raise ValueError(f"Unsupported tool type: {tool_type}")
        validated.append(dict(entry))
    return validated


@dataclass(frozen=True)
class SkillPackage:
    """Encoded archive of a SKILL.md-anchored skill directory."""

    name: str
    description: str
    encoded_bundle: str
    files: tuple[str, ...]


def package_skill_dir(skill_dir: Path) -> SkillPackage:
    """Package and base64-encode a skill directory; requires SKILL.md at root."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        raise ValueError(f"Skill directory '{skill_dir}' is missing required SKILL.md.")

    file_map: dict[str, str] = {}
    for file_path in sorted(p for p in skill_dir.rglob("*") if p.is_file()):
        rel = file_path.relative_to(skill_dir).as_posix()
        file_map[rel] = file_path.read_text(encoding="utf-8")

    description = ""
    for line in file_map["SKILL.md"].splitlines():
        if line.startswith("description:"):
            description = line.split(":", 1)[1].strip()
            break

    encoded = base64.b64encode(json.dumps(file_map).encode("utf-8")).decode("ascii")
    return SkillPackage(
        name=skill_dir.name,
        description=description or skill_dir.name,
        encoded_bundle=encoded,
        files=tuple(file_map.keys()),
    )


@dataclass(frozen=True)
class SkillVersion:
    """Immutable version stored inside a regional Skill Registry."""

    skill_name: str
    version: str
    region: str
    resource_path: str
    description: str
    files: dict[str, str]


@dataclass
class SkillOperation:
    """Long-Running Operation handle for regional Skill Registry creation."""

    operation_id: str
    done: bool = False
    polls_remaining: int = 1
    result: SkillVersion | None = None


class RegionalSkillRegistry:
    """Regional Skill Registry (skills live in a specific region; agents/interactions are global)."""

    def __init__(self, project: str, region: str) -> None:
        if not region or region.lower() == "global":
            raise ValueError("Skill Registry is regional and requires a specific region (e.g., us-central1).")
        self.project = project
        self.region = region
        self._versions: dict[str, list[SkillVersion]] = {}
        self._pending: dict[str, tuple[SkillOperation, SkillPackage]] = {}

    def create_skill(self, package: SkillPackage, polls_required: int = 1) -> SkillOperation:
        """Start an LRO to publish or add a new version of a packaged skill."""
        op = SkillOperation(
            operation_id=f"skill-op-{uuid.uuid4().hex[:8]}",
            done=polls_required <= 0,
            polls_remaining=max(0, polls_required),
        )
        if op.done:
            op.result = self._commit_package(package)
        else:
            self._pending[op.operation_id] = (op, package)
        return op

    def poll_operation(self, operation_id: str) -> SkillOperation:
        if operation_id not in self._pending:
            raise KeyError(f"Unknown skill operation: {operation_id}")
        op, pkg = self._pending[operation_id]
        op.polls_remaining -= 1
        if op.polls_remaining <= 0:
            self._pending.pop(operation_id)
            op.result = self._commit_package(pkg)
            op.done = True
        return op

    def _commit_package(self, package: SkillPackage) -> SkillVersion:
        decoded_files = json.loads(base64.b64decode(package.encoded_bundle).decode("utf-8"))
        existing = self._versions.setdefault(package.name, [])
        version_id = f"v{len(existing) + 1}"
        resource_path = (
            f"projects/{self.project}/locations/{self.region}"
            f"/skills/{package.name}/skill_versions/{version_id}"
        )
        ver = SkillVersion(
            skill_name=package.name,
            version=version_id,
            region=self.region,
            resource_path=resource_path,
            description=package.description,
            files=decoded_files,
        )
        existing.append(ver)
        return ver

    def list_skills(self) -> list[SkillVersion]:
        """Return the latest version of every skill in this project and region."""
        return [versions[-1] for versions in self._versions.values() if versions]

    def search(self, query: str) -> list[SkillVersion]:
        """Return ranked skills matching query terms across name and description."""
        terms = [t for t in query.lower().split() if t]
        scored: list[tuple[int, SkillVersion]] = []
        for skill in self.list_skills():
            haystack = f"{skill.skill_name} {skill.description}".lower()
            score = sum(1 for term in terms if term in haystack)
            if score > 0:
                scored.append((score, skill))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [pair[1] for pair in scored]

    def resolve_mount(self, ref_or_path: str, target: str = "/.agent/skills") -> dict[str, str]:
        """Resolve either a pinned skill_versions path (prod) or unpinned skill path (dev)."""
        if "/skill_versions/" in ref_or_path:
            skill_part, version_id = ref_or_path.split("/skill_versions/", 1)
            skill_name = skill_part.rsplit("/skills/", 1)[-1]
            for ver in self._versions.get(skill_name, []):
                if ver.version == version_id:
                    return {f"{target}/{skill_name}/{k}": v for k, v in ver.files.items()}
            raise KeyError(f"Pinned skill version not found: {ref_or_path}")

        skill_name = ref_or_path.rsplit("/skills/", 1)[-1]
        versions = self._versions.get(skill_name)
        if not versions:
            raise KeyError(f"Skill not found: {ref_or_path}")
        latest = versions[-1]
        return {f"{target}/{skill_name}/{k}": v for k, v in latest.files.items()}


def run_local_function_turn(
    tool_call_request: dict[str, Any],
    local_registry: dict[str, Callable[..., Any]],
) -> dict[str, Any]:
    """Execute a model-requested local function in the caller's process for the next turn."""
    fn_name = tool_call_request["name"]
    if fn_name not in local_registry:
        raise KeyError(f"Local function '{fn_name}' is not registered.")
    result = local_registry[fn_name](**tool_call_request.get("args", {}))
    return {"tool_response": {"name": fn_name, "result": result}}


def run_opt_in_search(query: str, enabled_tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Simulate opt-in google_search returning citations in a separate annotations block."""
    if not any(t.get("type") == "google_search" for t in enabled_tools):
        raise PermissionError("google_search is opt-in and was not included in tools.")
    return {
        "answer": f"Search findings for: {query}",
        "annotations": [
            {"title": "Retail Weather & Demand Report Q3", "uri": "https://example.com/q3-weather"},
            {"title": "Northeast Foot Traffic Index", "uri": "https://example.com/ne-traffic"},
        ],
    }
