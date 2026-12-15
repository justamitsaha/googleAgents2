"""Agent Runtime deployment, Discovery Engine registration, and Gemini sharing model."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

VALID_SOURCE_KINDS = {"in_memory", "local_source", "container_image", "git_repo"}
PrincipalKind = Literal["user_email", "group_email", "workforce_identity", "all_users"]

_REASONING_ENGINE_RE = re.compile(
    r"^projects/([^/]+)/locations/([^/]+)/reasoningEngines/([^/]+)$"
)


@dataclass(frozen=True)
class AgentTree:
    """Multi-agent project rooted at `root_agent` that deploys as one reasoningEngine."""

    root_agent_name: str
    sub_agents: tuple[str, ...] = ()

    @property
    def all_hosted_agents(self) -> tuple[str, ...]:
        return (self.root_agent_name, *self.sub_agents)


@dataclass(frozen=True)
class ReasoningEngineResource:
    """Deployed Agent Runtime resource returned by CLI or client.agent_engines.create."""

    resource_path: str
    project: str
    region: str
    display_name: str
    source_kind: str
    hosted_agents: tuple[str, ...]
    config: dict[str, Any]

    @property
    def numeric_id(self) -> str:
        return self.resource_path.rsplit("/", 1)[-1]


def build_adk_cli_command(project: str, region: str, display_name: str, agent_dir: str) -> str:
    """Build the standard `adk deploy agent_engine` command."""
    return (
        f'adk deploy agent_engine --project={project} --region={region} '
        f'--display_name="{display_name}" {agent_dir}'
    )


class AgentRuntimeDeployer:
    """Models `client.agent_engines.create()` and CLI wrappers to Agent Runtime."""

    def __init__(self) -> None:
        self._deployed: dict[str, ReasoningEngineResource] = {}

    def create(
        self,
        *,
        project: str,
        region: str,
        agent_tree: AgentTree,
        source_kind: str = "local_source",
        config: dict[str, Any] | None = None,
    ) -> ReasoningEngineResource:
        """Deploy the full root_agent tree as one reasoningEngine resource."""
        if source_kind not in VALID_SOURCE_KINDS:
            raise ValueError(
                f"Invalid deployment source '{source_kind}'. Expected one of {sorted(VALID_SOURCE_KINDS)}."
            )

        cfg = dict(config or {})
        min_i = int(cfg.get("min_instances", 0))
        max_i = int(cfg.get("max_instances", 1))
        if min_i < 0 or max_i < 1 or min_i > max_i:
            raise ValueError(f"Invalid scaling bounds: min_instances={min_i}, max_instances={max_i}.")

        resource_id = str(int(uuid.uuid4().int % 10_000_000_000))
        path = f"projects/{project}/locations/{region}/reasoningEngines/{resource_id}"
        res = ReasoningEngineResource(
            resource_path=path,
            project=project,
            region=region,
            display_name=str(cfg.get("display_name", agent_tree.root_agent_name)),
            source_kind=source_kind,
            hosted_agents=agent_tree.all_hosted_agents,
            config=cfg,
        )
        self._deployed[path] = res
        return res


def is_region_compatible(app_location: str, agent_region: str) -> bool:
    """Enforce Gemini app <-> Agent Runtime region compatibility."""
    app_loc = app_location.strip().lower()
    region = agent_region.strip().lower()
    if app_loc == "global":
        return True
    return region.startswith(f"{app_loc}-")


@dataclass
class RegisteredGeminiAgent:
    """Agent registered into a Gemini app via Discovery Engine API."""

    app_project: str
    app_id: str
    app_location: str
    display_name: str
    description: str
    reasoning_engine: str
    rest_payload: dict[str, Any]
    shared_principals: list[dict[str, str]] = field(default_factory=list)


class GeminiRegistrationService:
    """Handles Discovery Engine registration, cross-project IAM checks, and sharing ACLs."""

    def __init__(self, project_iam: dict[str, set[str]] | None = None) -> None:
        # Maps hosting_project -> set of roles granted to Gemini Discovery Engine service agent.
        self._project_iam = project_iam if project_iam is not None else {}
        self._registered: dict[str, RegisteredGeminiAgent] = {}

    def grant_cross_project_role(self, hosting_project: str) -> None:
        """Grant Discovery Engine Service Agent role in the agent's hosting project."""
        self._project_iam.setdefault(hosting_project, set()).add("roles/discoveryengine.serviceAgent")

    def register(
        self,
        *,
        app_project: str,
        app_id: str,
        app_location: str,
        display_name: str,
        description: str,
        reasoning_engine: str,
        caller_is_gemini_admin: bool = True,
        discovery_engine_enabled: bool = True,
        user_auth_config: dict[str, Any] | None = None,
    ) -> RegisteredGeminiAgent:
        """Register a deployed reasoningEngine in Gemini (separate from Agent Registry)."""
        if not caller_is_gemini_admin:
            raise PermissionError("Gemini Admin role is required to register agents.")
        if not discovery_engine_enabled:
            raise RuntimeError("Discovery Engine API must be enabled.")
        if not description.strip():
            raise ValueError("description is required so the Gemini model knows when to invoke the agent.")

        match = _REASONING_ENGINE_RE.match(reasoning_engine)
        if not match:
            raise ValueError(f"Invalid reasoningEngine path: {reasoning_engine}")
        agent_project, agent_region, _resource_id = match.groups()

        if not is_region_compatible(app_location, agent_region):
            raise ValueError(
                f"Region mismatch: Gemini app location '{app_location}' cannot bind agent in '{agent_region}'."
            )

        if agent_project != app_project:
            roles = self._project_iam.get(agent_project, set())
            if "roles/discoveryengine.serviceAgent" not in roles:
                raise PermissionError(
                    f"Cross-project registration blocked: grant 'roles/discoveryengine.serviceAgent' "
                    f"to the Gemini service agent in hosting project '{agent_project}'."
                )

        payload: dict[str, Any] = {
            "displayName": display_name,
            "description": description,
            "adkAgentDefinition": {
                "provisionedReasoningEngine": {
                    "reasoningEngine": reasoning_engine,
                }
            },
        }
        if user_auth_config:
            payload["authorization"] = dict(user_auth_config)

        registered = RegisteredGeminiAgent(
            app_project=app_project,
            app_id=app_id,
            app_location=app_location,
            display_name=display_name,
            description=description,
            reasoning_engine=reasoning_engine,
            rest_payload=payload,
        )
        self._registered[f"{app_id}:{display_name}"] = registered
        return registered

    def share(
        self,
        agent: RegisteredGeminiAgent,
        principal_type: PrincipalKind,
        identifier: str,
        role: str = "roles/discoveryengine.viewer",
    ) -> list[dict[str, str]]:
        """Share a registered agent with users, groups, WIF pools, or org-wide all_users."""
        entry = {"principal_type": principal_type, "identifier": identifier, "role": role}
        agent.shared_principals.append(entry)
        return list(agent.shared_principals)
