"""Reference implementation of Control Plane (Agents API), LROs, and Data Plane (Interactions API)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

ToolKind = Literal["built_in", "mcp", "local"]


@dataclass(frozen=True)
class ToolSpec:
    """Binds a tool name and kind (built_in, mcp, or local) to its executable handler."""

    name: str
    kind: ToolKind
    handler: Callable[..., Any]


@dataclass(frozen=True)
class EnvironmentBounds:
    """Developer-declared data mounts and outbound network allowlist for the sandbox."""

    mounted_files: dict[str, str] = field(default_factory=dict)
    network_allowlist: tuple[str, ...] = ()


@dataclass
class AgentDefinition:
    """Persistent agent configuration stored on the Control Plane until deleted."""

    id: str
    base_agent: str
    system_instruction: str
    tools: dict[str, ToolSpec] = field(default_factory=dict)
    environment: EnvironmentBounds = field(default_factory=EnvironmentBounds)


@dataclass
class LongRunningOperation:
    """Handle returned by control-plane mutations such as client.agents.create."""

    operation_id: str
    target_agent_id: str
    done: bool = False
    polls_until_done: int = 1
    result: AgentDefinition | None = None


class AgentsControlPlane:
    """Control Plane (Agents API): CRUD for persistent agent definitions + LRO tracking."""

    def __init__(self) -> None:
        self._agents: dict[str, AgentDefinition] = {}
        self._operations: dict[str, LongRunningOperation] = {}
        self._pending_defs: dict[str, AgentDefinition] = {}

    def create(
        self,
        id: str,
        base_agent: str,
        system_instruction: str,
        tools: list[ToolSpec] | None = None,
        environment: EnvironmentBounds | None = None,
        polls_until_done: int = 1,
    ) -> LongRunningOperation:
        """Submit agent creation and return an LRO handle to poll until done."""
        if id in self._agents or id in self._pending_defs:
            raise ValueError(f"Agent '{id}' already exists.")

        tool_map = {t.name: t for t in (tools or [])}
        definition = AgentDefinition(
            id=id,
            base_agent=base_agent,
            system_instruction=system_instruction,
            tools=tool_map,
            environment=environment or EnvironmentBounds(),
        )
        op_id = f"op-{uuid.uuid4().hex[:8]}"
        op = LongRunningOperation(
            operation_id=op_id,
            target_agent_id=id,
            done=polls_until_done <= 0,
            polls_until_done=max(0, polls_until_done),
        )
        if op.done:
            self._agents[id] = definition
            op.result = definition
        else:
            self._pending_defs[id] = definition

        self._operations[op_id] = op
        return op

    def poll_operation(self, operation_id: str) -> LongRunningOperation:
        """Advance and inspect an LRO until done=True and the agent is persisted."""
        if operation_id not in self._operations:
            raise KeyError(f"Unknown operation '{operation_id}'.")

        op = self._operations[operation_id]
        if op.done:
            return op

        op.polls_until_done -= 1
        if op.polls_until_done <= 0:
            definition = self._pending_defs.pop(op.target_agent_id)
            self._agents[op.target_agent_id] = definition
            op.result = definition
            op.done = True
        return op

    def get(self, agent_id: str) -> AgentDefinition:
        if agent_id not in self._agents:
            raise KeyError(f"Agent '{agent_id}' not found on control plane.")
        return self._agents[agent_id]

    def update(self, agent_id: str, system_instruction: str) -> AgentDefinition:
        agent = self.get(agent_id)
        agent.system_instruction = system_instruction
        return agent

    def delete(self, agent_id: str) -> None:
        if agent_id not in self._agents:
            raise KeyError(f"Agent '{agent_id}' not found on control plane.")
        del self._agents[agent_id]


@dataclass
class InteractionResult:
    """Ephemeral result of a single Data Plane interaction run."""

    interaction_id: str
    agent_id: str
    input_text: str
    output: Any
    trace: list[dict[str, Any]]
    halted_reason: str


class EphemeralSandbox:
    """Platform-managed runtime environment provisioned per interaction."""

    def __init__(self, environment: EnvironmentBounds) -> None:
        self.filesystem: dict[str, str] = dict(environment.mounted_files)
        self.network_allowlist = environment.network_allowlist

    def read_mounted_file(self, path: str) -> str:
        if path not in self.filesystem:
            raise FileNotFoundError(f"Mounted file '{path}' not present in sandbox.")
        return self.filesystem[path]

    def write_workspace_file(self, path: str, content: str) -> None:
        self.filesystem[path] = content


class InteractionsDataPlane:
    """Data Plane (Interactions API): runs ephemeral reason-act loops over stored agents."""

    def __init__(
        self,
        control_plane: AgentsControlPlane,
        planner_fn: Callable[[AgentDefinition, str, EphemeralSandbox, list[dict[str, Any]]], dict[str, Any]],
    ) -> None:
        self._control_plane = control_plane
        self._planner_fn = planner_fn

    def create(self, agent: str, input: str, max_steps: int = 8) -> InteractionResult:
        """Retrieve stored agent config, provision sandbox, and execute the reason-act loop."""
        definition = self._control_plane.get(agent)
        sandbox = EphemeralSandbox(definition.environment)
        trace: list[dict[str, Any]] = []

        for step_index in range(1, max_steps + 1):
            action = self._planner_fn(definition, input, sandbox, trace)
            if action["type"] == "final":
                return InteractionResult(
                    interaction_id=f"int-{uuid.uuid4().hex[:8]}",
                    agent_id=definition.id,
                    input_text=input,
                    output=action["output"],
                    trace=trace,
                    halted_reason="completed",
                )

            if action["type"] != "tool_call":
                raise ValueError(f"Unsupported orchestrator action: {action}")

            tool_name = action["tool"]
            if tool_name not in definition.tools:
                raise PermissionError(f"Tool '{tool_name}' not permitted on agent '{definition.id}'.")

            tool = definition.tools[tool_name]
            args = action.get("args", {})
            observation = tool.handler(sandbox=sandbox, **args) if tool.kind == "built_in" else tool.handler(**args)
            trace.append(
                {
                    "step": step_index,
                    "tool": tool_name,
                    "kind": tool.kind,
                    "args": args,
                    "observation": observation,
                }
            )

        return InteractionResult(
            interaction_id=f"int-{uuid.uuid4().hex[:8]}",
            agent_id=definition.id,
            input_text=input,
            output=None,
            trace=trace,
            halted_reason="max_steps_reached",
        )


class ManagedAgentsClient:
    """Unified client separating .agents (Control Plane) and .interactions (Data Plane)."""

    def __init__(
        self,
        planner_fn: Callable[[AgentDefinition, str, EphemeralSandbox, list[dict[str, Any]]], dict[str, Any]],
    ) -> None:
        self.agents = AgentsControlPlane()
        self.interactions = InteractionsDataPlane(self.agents, planner_fn)
