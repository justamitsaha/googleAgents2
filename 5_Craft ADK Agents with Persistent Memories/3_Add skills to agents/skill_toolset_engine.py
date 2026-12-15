"""ADK SkillToolset (L1/L2/L3 progressive disclosure), spec validator, and Skill Registry."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


@dataclass(frozen=True)
class Frontmatter:
    """L1 metadata loaded at startup across all configured skills."""

    name: str
    description: str


@dataclass(frozen=True)
class Resources:
    """L3 reference/script/asset resources loaded on demand via load_skill_resource."""

    references: dict[str, str] = field(default_factory=dict)
    scripts: dict[str, str] = field(default_factory=dict)
    assets: dict[str, str] = field(default_factory=dict)

    def get_resource(self, relative_path: str) -> str:
        rel = relative_path.replace("\\", "/").lstrip("./")
        if rel.startswith("references/"):
            key = rel.removeprefix("references/")
            if key in self.references:
                return self.references[key]
        elif rel.startswith("scripts/"):
            key = rel.removeprefix("scripts/")
            if key in self.scripts:
                return self.scripts[key]
        elif rel.startswith("assets/"):
            key = rel.removeprefix("assets/")
            if key in self.assets:
                return self.assets[key]
        raise FileNotFoundError(f"Resource '{relative_path}' not found in skill.")


@dataclass(frozen=True)
class Skill:
    """Models `google.adk.skills.models.Skill`."""

    frontmatter: Frontmatter
    instructions: str
    resources: Resources = field(default_factory=Resources)


class models:
    """Namespace mirroring `from google.adk.skills import models`."""

    Frontmatter = Frontmatter
    Resources = Resources
    Skill = Skill


def parse_skill_markdown(raw_text: str) -> tuple[Frontmatter, str]:
    """Extract YAML frontmatter (`name`, `description`) and L2 Markdown body."""
    match = _FRONTMATTER_RE.match(raw_text.strip())
    if not match:
        raise ValueError("SKILL.md must begin with YAML frontmatter delimited by '---'.")

    header_block, body = match.group(1), match.group(2).strip()
    meta: dict[str, str] = {}
    current_key: str | None = None

    for line in header_block.splitlines():
        if line.startswith((" ", "\t")) and current_key:
            meta[current_key] = f"{meta[current_key]} {line.strip()}".strip()
        elif ":" in line:
            key, val = line.split(":", 1)
            current_key = key.strip()
            meta[current_key] = val.strip().strip("\"'")

    name = meta.get("name", "")
    description = meta.get("description", "")
    if not name or not description:
        raise ValueError("SKILL.md frontmatter requires both 'name' and 'description'.")
    return Frontmatter(name=name, description=description), body


def validate_skill_spec(skill_md_text: str) -> Frontmatter:
    """Validate agentskills.io rules enforced by Pattern 4 (Meta Skill) instructions."""
    lines = skill_md_text.splitlines()
    if len(lines) >= 500:
        raise ValueError(f"SKILL.md must stay under 500 lines (got {len(lines)}).")

    fm, _body = parse_skill_markdown(skill_md_text)
    if len(fm.name) > 64 or not _KEBAB_RE.match(fm.name):
        raise ValueError(
            f"Skill name '{fm.name}' must be kebab-case and max 64 characters."
        )
    if len(fm.description) >= 1024:
        raise ValueError(
            f"Skill description must be under 1024 characters (got {len(fm.description)})."
        )
    return fm


def load_skill_from_dir(skill_dir: Path) -> Skill:
    """Load a Pattern 2/3 file-based or external skill directory into a Skill object."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        raise FileNotFoundError(f"Missing SKILL.md in '{skill_dir}'.")

    raw_text = skill_md.read_text(encoding="utf-8")
    validate_skill_spec(raw_text)
    frontmatter, instructions = parse_skill_markdown(raw_text)

    def _read_subdir(sub: str) -> dict[str, str]:
        folder = skill_dir / sub
        if not folder.is_dir():
            return {}
        return {
            p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(folder.rglob("*"))
            if p.is_file()
        }

    resources = Resources(
        references=_read_subdir("references"),
        scripts=_read_subdir("scripts"),
        assets=_read_subdir("assets"),
    )
    return Skill(frontmatter=frontmatter, instructions=instructions, resources=resources)


class SkillToolset:
    """Implements ADK SkillToolset with auto-generated L1, L2, and L3 tools."""

    def __init__(self, skills: list[Skill]) -> None:
        self._skills = {s.frontmatter.name: s for s in skills}

    def list_skills(self) -> list[dict[str, str]]:
        """L1 tool: return only skill names and descriptions."""
        return [
            {"name": s.frontmatter.name, "description": s.frontmatter.description}
            for s in self._skills.values()
        ]

    def load_skill(self, name: str) -> str:
        """L2 tool: load full SKILL.md instructions on demand."""
        if name not in self._skills:
            raise KeyError(f"Skill '{name}' not found.")
        return self._skills[name].instructions

    def load_skill_resource(self, skill_name: str, resource_path: str) -> str:
        """L3 tool: load reference/script/asset file on demand."""
        if skill_name not in self._skills:
            raise KeyError(f"Skill '{skill_name}' not found.")
        return self._skills[skill_name].resources.get_resource(resource_path)

    def measure_baseline_savings(self) -> dict[str, int | float]:
        """Compare L1 startup tokens against monolithic prompt concatenation."""
        l1_chars = sum(len(s.frontmatter.name) + len(s.frontmatter.description) for s in self._skills.values())
        monolithic_chars = l1_chars + sum(
            len(s.instructions) + sum(len(v) for v in s.resources.references.values())
            for s in self._skills.values()
        )
        l1_tokens = max(1, math.ceil(l1_chars / 4))
        mono_tokens = max(1, math.ceil(monolithic_chars / 4))
        return {
            "l1_tokens": l1_tokens,
            "monolithic_tokens": mono_tokens,
            "reduction_pct": round((1.0 - (l1_tokens / mono_tokens)) * 100.0, 2),
        }


@dataclass(frozen=True)
class SkillRevision:
    """Immutable snapshot of a specific skill version in Skill Registry."""

    name: str
    revision_id: str
    description: str
    parent_skill: str
    content: dict[str, str]
    created_at: datetime


@dataclass
class SkillEntity:
    """Mutable top-level Skill resource in Skill Registry."""

    name: str
    skill_id: str
    display_name: str
    description: str
    default_revision: str
    created_at: datetime
    updated_at: datetime
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievedSkillMatch:
    skill_name: str
    description: str
    score: int


@dataclass(frozen=True)
class RetrieveSkillsResponse:
    retrieved_skills: tuple[RetrievedSkillMatch, ...]


class SkillsRegistryNamespace:
    """Implements `client.skills.create / get / list / retrieve / delete`."""

    def __init__(self, project: str, location: str) -> None:
        self.project = project
        self.location = location
        self._skills: dict[str, SkillEntity] = {}
        self._revisions: dict[str, list[SkillRevision]] = {}

    def create(
        self,
        *,
        skill_id: str,
        display_name: str,
        description: str,
        config: dict[str, Any],
    ) -> SkillEntity:
        """Create or add an immutable revision from `config['local_path']` (simulates LRO)."""
        local_path = Path(config["local_path"])
        loaded = load_skill_from_dir(local_path)
        now = datetime.now(timezone.utc)
        skill_name = f"projects/{self.project}/locations/{self.location}/skills/{skill_id}"

        revs = self._revisions.setdefault(skill_id, [])
        rev_id = f"rev-{len(revs) + 1}"
        rev_name = f"{skill_name}/revisions/{rev_id}"
        revs.append(
            SkillRevision(
                name=rev_name,
                revision_id=rev_id,
                description=description,
                parent_skill=skill_name,
                content={"SKILL.md": loaded.instructions, **loaded.resources.references},
                created_at=now,
            )
        )

        if skill_id in self._skills:
            entity = self._skills[skill_id]
            entity.display_name = display_name
            entity.description = description
            entity.default_revision = rev_name
            entity.updated_at = now
        else:
            entity = SkillEntity(
                name=skill_name,
                skill_id=skill_id,
                display_name=display_name,
                description=description,
                default_revision=rev_name,
                created_at=now,
                updated_at=now,
            )
            self._skills[skill_id] = entity
        return entity

    def get(self, skill_id: str) -> SkillEntity:
        if skill_id not in self._skills:
            raise KeyError(f"Skill '{skill_id}' not found.")
        return self._skills[skill_id]

    def list(self) -> list[SkillEntity]:
        return list(self._skills.values())

    def get_revisions(self, skill_id: str) -> tuple[SkillRevision, ...]:
        return tuple(self._revisions.get(skill_id, ()))

    def delete(self, skill_id: str) -> None:
        if skill_id not in self._skills:
            raise KeyError(f"Skill '{skill_id}' not found.")
        del self._skills[skill_id]
        self._revisions.pop(skill_id, None)

    def retrieve(self, *, query: str, config: dict[str, Any] | None = None) -> RetrieveSkillsResponse:
        top_k = int((config or {}).get("top_k", 3))
        terms = {t for t in query.lower().split() if len(t) > 2}
        scored: list[tuple[int, SkillEntity]] = []
        for entity in self._skills.values():
            haystack = f"{entity.skill_id} {entity.display_name} {entity.description}".lower()
            score = sum(1 for t in terms if t in haystack)
            if score > 0:
                scored.append((score, entity))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        matches = tuple(
            RetrievedSkillMatch(skill_name=e.name, description=e.description, score=s)
            for s, e in scored[:top_k]
        )
        return RetrieveSkillsResponse(retrieved_skills=matches)


class AgentPlatformClient:
    """Mirrors `agentplatform.Client(project=..., location=...)`."""

    def __init__(self, project: str, location: str) -> None:
        self.skills = SkillsRegistryNamespace(project=project, location=location)
