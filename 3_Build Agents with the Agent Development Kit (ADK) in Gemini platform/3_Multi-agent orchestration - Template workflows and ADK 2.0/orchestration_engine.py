"""Multi-agent orchestration engine: template agents, ADK 2.0 Workflow graphs, and task modes."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

DelegationMode = Literal["chat", "task", "single_turn"]


class ExitLoopSignal(Exception):
    """Raised or returned via exit_loop() to terminate a LoopAgent early."""


def exit_loop() -> None:
    """Signal LoopAgent to terminate cleanly after the current sub-agent completes."""
    raise ExitLoopSignal()


@dataclass(eq=False)
class SimpleAgent:
    """Runnable agent node for template workflows, graphs, and task collaboration."""

    name: str
    handler: Callable[[Any, dict[str, Any]], Any]
    description: str = ""
    output_key: str | None = None
    mode: DelegationMode = "chat"
    sub_agents: list[SimpleAgent] = field(default_factory=list)
    internal_reasoning: str = "hidden specialist chain-of-thought"

    def __post_init__(self) -> None:
        if self.mode in ("task", "single_turn") and self.sub_agents:
            raise ValueError(
                f"Agent '{self.name}' with mode='{self.mode}' must be a leaf node (cannot have sub_agents)."
            )

    def run(self, node_input: Any, state: dict[str, Any]) -> Any:
        result = self.handler(node_input, state)
        if self.output_key is not None:
            state[self.output_key] = result
        return result


class SequentialAgent:
    """Template workflow agent running sub_agents one after another with shared state."""

    def __init__(self, name: str, sub_agents: list[SimpleAgent | Any]) -> None:
        self.name = name
        self.sub_agents = sub_agents

    def run(self, initial_input: Any, state: dict[str, Any] | None = None) -> dict[str, Any]:
        shared = state if state is not None else {}
        current = initial_input
        for sub in self.sub_agents:
            current = sub.run(current, shared)
        return {"last_output": current, "state": shared}


class ParallelAgent:
    """Template workflow agent running independent sub_agents concurrently."""

    def __init__(self, name: str, sub_agents: list[SimpleAgent]) -> None:
        self.name = name
        self.sub_agents = sub_agents

    def run(self, initial_input: Any, state: dict[str, Any] | None = None) -> dict[str, Any]:
        shared = state if state is not None else {}
        outputs: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=max(1, len(self.sub_agents))) as pool:
            futures = {
                sub.name: pool.submit(sub.run, initial_input, dict(shared))
                for sub in self.sub_agents
            }
            for sub in self.sub_agents:
                res = futures[sub.name].result()
                outputs[sub.name] = res
                if sub.output_key:
                    shared[sub.output_key] = res
        return {"outputs": outputs, "state": shared}


class LoopAgent:
    """Template workflow agent repeating sub_agents until exit_loop() or max_iterations."""

    def __init__(self, name: str, sub_agents: list[SimpleAgent], max_iterations: int = 5) -> None:
        if max_iterations < 1:
            raise ValueError("max_iterations must be >= 1.")
        self.name = name
        self.sub_agents = sub_agents
        self.max_iterations = max_iterations

    def run(self, initial_input: Any, state: dict[str, Any] | None = None) -> dict[str, Any]:
        shared = state if state is not None else {}
        current = initial_input
        iterations_run = 0

        for iteration in range(1, self.max_iterations + 1):
            iterations_run = iteration
            try:
                for sub in self.sub_agents:
                    current = sub.run(current, shared)
            except ExitLoopSignal:
                return {"iterations": iterations_run, "exited_early": True, "last_output": current, "state": shared}

        return {"iterations": iterations_run, "exited_early": False, "last_output": current, "state": shared}


@dataclass(frozen=True)
class Event:
    """Graph data envelope carrying payload and optional conditional route label."""

    payload: Any = None
    route: str | None = None


@dataclass(frozen=True)
class JoinNode:
    """Collects outputs from all parallel incoming graph branches."""

    name: str


class Workflow:
    """ADK 2.0 directed graph supporting sequential chains, Event(route=...), and fan-out/JoinNode."""

    def __init__(self, name: str, edges: list[tuple[Any, ...]]) -> None:
        self.name = name
        self._conditional: dict[Any, dict[str, Any]] = {}
        self._fanout: dict[Any, list[Any]] = {}
        self._incoming_counts: dict[Any, int] = {}
        self._parse_edges(edges)

    def _node_key(self, node: Any) -> Any:
        return node

    def _parse_edges(self, edges: list[tuple[Any, ...]]) -> None:
        for edge in edges:
            if len(edge) == 2 and isinstance(edge[1], dict):
                src, route_map = edge
                self._conditional[src] = dict(route_map)
                for target in route_map.values():
                    self._incoming_counts[target] = self._incoming_counts.get(target, 0) + 1
            else:
                for src, dst in zip(edge, edge[1:]):
                    self._fanout.setdefault(src, []).append(dst)
                    self._incoming_counts[dst] = self._incoming_counts.get(dst, 0) + 1

    def _invoke_node(self, node: Any, node_input: Any, state: dict[str, Any]) -> Any:
        if isinstance(node, JoinNode):
            return node_input
        if isinstance(node, SimpleAgent):
            return node.run(node_input, state)
        if callable(node):
            return node(node_input)
        raise TypeError(f"Unsupported graph node: {node!r}")

    def run(self, initial_input: Any, state: dict[str, Any] | None = None) -> dict[str, Any]:
        shared = state if state is not None else {}
        executed: list[str] = []
        current_nodes = self._fanout.get("START", [])
        if not current_nodes:
            raise ValueError("Workflow requires at least one edge from 'START'.")

        frontier: list[tuple[Any, Any]] = [(node, initial_input) for node in current_nodes]
        join_buffers: dict[JoinNode, list[tuple[str, Any]]] = {}
        last_output: Any = initial_input

        while frontier:
            next_frontier: list[tuple[Any, Any]] = []
            for node, payload in frontier:
                node_name = getattr(node, "name", getattr(node, "__name__", str(node)))
                executed.append(node_name)
                raw_out = self._invoke_node(node, payload, shared)

                if isinstance(raw_out, Event) and raw_out.route is not None:
                    route_map = self._conditional.get(node, {})
                    if raw_out.route not in route_map:
                        raise KeyError(f"Route '{raw_out.route}' not found in edges for '{node_name}'.")
                    next_frontier.append((route_map[raw_out.route], raw_out.payload))
                    last_output = raw_out.payload
                    continue

                out_val = raw_out.payload if isinstance(raw_out, Event) else raw_out
                last_output = out_val
                targets = self._fanout.get(node, [])

                if len(targets) > 1:
                    # Unlabelled multi-edge fan-out executes concurrently.
                    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
                        futs = [(t, pool.submit(self._invoke_node, t, out_val, shared)) for t in targets]
                        for t, fut in futs:
                            t_name = getattr(t, "name", getattr(t, "__name__", str(t)))
                            executed.append(t_name)
                            t_val = fut.result()
                            last_output = t_val
                            for after_t in self._fanout.get(t, []):
                                if isinstance(after_t, JoinNode):
                                    buf = join_buffers.setdefault(after_t, [])
                                    buf.append((t_name, t_val))
                                    if len(buf) == self._incoming_counts[after_t]:
                                        merged = {k: v for k, v in buf}
                                        next_frontier.append((after_t, merged))
                                else:
                                    next_frontier.append((after_t, t_val))
                else:
                    for t in targets:
                        if isinstance(t, JoinNode):
                            buf = join_buffers.setdefault(t, [])
                            buf.append((node_name, out_val))
                            if len(buf) == self._incoming_counts[t]:
                                next_frontier.append((t, {k: v for k, v in buf}))
                        else:
                            next_frontier.append((t, out_val))

            frontier = next_frontier

        return {"executed": executed, "output": last_output, "state": shared}


@dataclass(frozen=True)
class SessionBranch:
    """Dedicated audit branch recorded per sub-agent delegation."""

    tool_name: str
    specialist: str
    mode: DelegationMode
    passed_input: Any
    structured_result: Any


class CoordinatorRunner:
    """Auto-generates request_task_<name> tools and enforces isolation & parallel single_turn."""

    def __init__(self, coordinator_name: str, sub_agents: list[SimpleAgent]) -> None:
        self.coordinator_name = coordinator_name
        self._specialists = {sub.name: sub for sub in sub_agents}
        self.generated_tools = [f"request_task_{sub.name}" for sub in sub_agents]

    def delegate_turn(
        self,
        calls: list[dict[str, Any]],
        user_clarification_fn: Callable[[str], str] | None = None,
    ) -> dict[str, Any]:
        """Execute one coordinator turn of delegation calls with mode-appropriate concurrency."""
        selected = [(c["tool"].removeprefix("request_task_"), c["task"]) for c in calls]
        modes = [self._specialists[name].mode for name, _ in selected]

        can_parallel = len(selected) > 1 and all(m == "single_turn" for m in modes)
        branches: list[SessionBranch] = []
        coordinator_visible_results: dict[str, Any] = {}

        def _run_one(spec_name: str, task_input: Any) -> SessionBranch:
            spec = self._specialists[spec_name]
            # Bidirectional isolation: specialist only receives `task_input`, not full chat history.
            isolated_state = {"delegated_task": task_input}
            if spec.mode == "task" and user_clarification_fn is not None:
                isolated_state["clarification"] = user_clarification_fn(spec_name)
            structured = spec.run(task_input, isolated_state)
            return SessionBranch(
                tool_name=f"request_task_{spec_name}",
                specialist=spec_name,
                mode=spec.mode,
                passed_input=task_input,
                structured_result=structured,
            )

        if can_parallel:
            with ThreadPoolExecutor(max_workers=len(selected)) as pool:
                futs = [pool.submit(_run_one, name, task) for name, task in selected]
                branches = [f.result() for f in futs]
        else:
            branches = [_run_one(name, task) for name, task in selected]

        for br in branches:
            # Coordinator receives ONLY the structured result, never specialist internal_reasoning.
            coordinator_visible_results[br.tool_name] = br.structured_result

        return {
            "executed_in_parallel": can_parallel,
            "coordinator_results": coordinator_visible_results,
            "audit_branches": branches,
        }
