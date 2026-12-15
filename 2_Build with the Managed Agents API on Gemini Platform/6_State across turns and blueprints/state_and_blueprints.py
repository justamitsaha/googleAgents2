"""Multi-turn state scopes (Environment, Interaction, Iteration) and blueprint composition."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

BlueprintVariant = Literal[
    "data_grounded",
    "single_skill",
    "mcp_integrated",
    "skill_library",
    "composite",
]


@dataclass
class EnvironmentWorkspace:
    """Outermost scope: persists sandbox files across interactions when env_id is reused."""

    env_id: str
    files: dict[str, str] = field(default_factory=dict)

    def write_file(self, path: str, content: str) -> None:
        self.files[path] = content

    def read_file(self, path: str) -> str:
        if path not in self.files:
            raise FileNotFoundError(f"'{path}' not found in sandbox '{self.env_id}'.")
        return self.files[path]


@dataclass
class IterationState:
    """Innermost scope: transient per-turn working context that resets on every iteration."""

    iteration_index: int
    transient_scratch: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class InteractionOutput:
    """Result of one Interaction scope run, exposing both handles for Turn N+1."""

    id: str
    environment: str
    dialogue_history: tuple[dict[str, str], ...]
    answer: str
    iteration_traces: tuple[dict[str, Any], ...]


IterationStepFn = Callable[[str, list[dict[str, str]], EnvironmentWorkspace, IterationState], dict[str, Any]]


class StatefulDataPlane:
    """Tracks persistent conversations (previous_interaction_id) and workspaces (env_id)."""

    def __init__(self, step_fn: IterationStepFn) -> None:
        self._step_fn = step_fn
        self._environments: dict[str, EnvironmentWorkspace] = {}
        self._conversations: dict[str, list[dict[str, str]]] = {}
        self.provision_count = 0

    def _resolve_environment(self, env_id: str | None) -> EnvironmentWorkspace:
        if env_id is None:
            new_id = f"env-{uuid.uuid4().hex[:8]}"
            self._environments[new_id] = EnvironmentWorkspace(env_id=new_id)
            self.provision_count += 1
            return self._environments[new_id]

        if env_id not in self._environments:
            raise KeyError(f"Unknown environment id: {env_id}")
        return self._environments[env_id]

    def create(
        self,
        agent: str,
        input: str,
        *,
        previous_interaction_id: str | None = None,
        environment: str | None = None,
        background: bool = True,
        store: bool = True,
        max_iterations: int = 5,
    ) -> InteractionOutput:
        """Run an interaction, optionally continuing conversation and/or reusing workspace."""
        if not background:
            raise ValueError("background=True is required.")

        workspace = self._resolve_environment(environment)
        history: list[dict[str, str]] = (
            list(self._conversations[previous_interaction_id])
            if previous_interaction_id
            else []
        )
        history.append({"role": "user", "text": input})

        traces: list[dict[str, Any]] = []
        final_answer = ""
        for idx in range(1, max_iterations + 1):
            # Iteration scope starts fresh on every loop step.
            iter_state = IterationState(iteration_index=idx)
            step_result = self._step_fn(input, history, workspace, iter_state)
            traces.append(
                {
                    "iteration": idx,
                    "had_prior_scratch": bool(step_result.get("saw_prior_scratch", False)),
                    "note": step_result.get("note", ""),
                }
            )
            if step_result.get("done"):
                final_answer = str(step_result["answer"])
                break

        history.append({"role": "model", "text": final_answer})
        run_id = f"int-{uuid.uuid4().hex[:8]}"
        if store:
            self._conversations[run_id] = history

        return InteractionOutput(
            id=run_id,
            environment=workspace.env_id,
            dialogue_history=tuple(history),
            answer=final_answer,
            iteration_traces=tuple(traces),
        )


@dataclass(frozen=True)
class AgentBlueprint:
    """Agent configuration produced from a shared core by varying only sources and tools."""

    id: str
    base_agent: str
    description: str
    system_instruction: str
    sources: tuple[dict[str, str], ...]
    tools: tuple[dict[str, str], ...]


class AgentBlueprintFactory:
    """Produces a family of specialized blueprints from one constant codebase/core."""

    def __init__(
        self,
        base_agent: str = "antigravity-preview-05-2026",
        description: str = "Cymbal retail analyst blueprint family",
        system_instruction: str = "Analyze Cymbal Retail data and report grounded findings.",
    ) -> None:
        self.base_agent = base_agent
        self.description = description
        self.system_instruction = system_instruction

    def build(self, variant: BlueprintVariant) -> AgentBlueprint:
        """Vary only `sources` and `tools` to derive each blueprint."""
        data_source = {"type": "gcs", "source": "gs://cymbal-sales", "target": "/.agent/data"}
        skill_diag = {"type": "skill", "source": "registry://retail-decline-diagnosis", "target": "/.agent/skills/diag"}
        skill_memo = {"type": "skill", "source": "registry://executive-memo", "target": "/.agent/skills/memo"}
        skill_forecast = {"type": "skill", "source": "registry://demand-forecast", "target": "/.agent/skills/forecast"}

        builtin_tools = [{"type": "code_execution"}, {"type": "filesystem"}]
        mcp_inventory = {"type": "mcp_server", "name": "inventory", "url": "https://mcp.cymbal.internal/inventory"}

        configs: dict[BlueprintVariant, tuple[list[dict[str, str]], list[dict[str, str]]]] = {
            "data_grounded": ([data_source], builtin_tools),
            "single_skill": ([skill_diag], builtin_tools),
            "mcp_integrated": ([], [*builtin_tools, mcp_inventory]),
            "skill_library": ([skill_diag, skill_memo, skill_forecast], builtin_tools),
            "composite": (
                [data_source, skill_diag, skill_memo, skill_forecast],
                [*builtin_tools, mcp_inventory],
            ),
        }
        sources, tools = configs[variant]
        return AgentBlueprint(
            id=f"cymbal-{variant.replace('_', '-')}",
            base_agent=self.base_agent,
            description=self.description,
            system_instruction=self.system_instruction,
            sources=tuple(sources),
            tools=tuple(tools),
        )
