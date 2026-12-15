"""Offline ADK core model: Agent, schema introspection, root_agent discovery, and LocalRunner."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any, Callable, get_type_hints

_PYTHON_TO_JSON_TYPE = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    dict: "object",
    list: "array",
}


class ModelCompatibilityError(ValueError):
    """Raised when combining output_schema with tools on a model that rejects both."""


def build_tool_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    """Build an ADK-style tool schema from a Python function's name, docstring, and type hints."""
    sig = inspect.signature(fn)
    hints = get_type_hints(fn)
    properties: dict[str, dict[str, str]] = {}
    required: list[str] = []

    for param_name, param in sig.parameters.items():
        py_type = hints.get(param_name, str)
        json_type = _PYTHON_TO_JSON_TYPE.get(py_type, "string")
        properties[param_name] = {"type": json_type}
        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    return {
        "name": fn.__name__,
        "description": inspect.getdoc(fn) or "",
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": required,
        },
    }


@dataclass
class Agent:
    """Offline model of ADK Agent (LlmAgent) validating required and multi-agent fields."""

    name: str
    model: str
    instruction: str
    description: str = ""
    tools: list[Callable[..., Any]] = field(default_factory=list)
    output_key: str | None = None
    output_schema: type[Any] | None = None
    allow_tools_with_output_schema: bool = False

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Agent requires a non-empty 'name'.")
        if not self.model.strip():
            raise ValueError("Agent requires a non-empty 'model'.")
        if not self.instruction.strip():
            raise ValueError("Agent requires a non-empty 'instruction'.")
        if self.output_schema is not None and self.tools and not self.allow_tools_with_output_schema:
            raise ModelCompatibilityError(
                f"Model '{self.model}' cannot combine output_schema with tools on agent '{self.name}'."
            )

    def tool_schemas(self) -> list[dict[str, Any]]:
        return [build_tool_schema(fn) for fn in self.tools]


def load_root_agent(module: ModuleType) -> Agent:
    """Discover the mandatory module-level `root_agent` variable required by ADK runners."""
    if not hasattr(module, "root_agent"):
        raise LookupError(
            f"Module '{module.__name__}' is missing mandatory module-level variable 'root_agent'."
        )
    return getattr(module, "root_agent")


@dataclass(frozen=True)
class TraceEvent:
    """Single trace item shown in `adk web` trace view or `adk run` REPL."""

    kind: str
    detail: dict[str, Any]


ModelFn = Callable[[Agent, str, list[dict[str, Any]], dict[str, Any]], dict[str, Any]]


class LocalRunner:
    """Manages the ADK event loop: routes messages, dispatches tools, and populates output_key."""

    def __init__(self, agent: Agent, model_fn: ModelFn) -> None:
        self.agent = agent
        self._model_fn = model_fn
        self._tool_map = {fn.__name__: fn for fn in agent.tools}

    def run(
        self,
        user_message: str,
        session_state: dict[str, Any] | None = None,
        max_turns: int = 5,
    ) -> dict[str, Any]:
        """Run a user message through the agent loop and return answer, trace, and state."""
        state = session_state if session_state is not None else {}
        schemas = self.agent.tool_schemas()
        tool_history: list[dict[str, Any]] = []
        trace: list[TraceEvent] = []

        final_response = ""
        for turn in range(1, max_turns + 1):
            trace.append(TraceEvent(kind="model_call", detail={"turn": turn, "model": self.agent.model}))
            decision = self._model_fn(self.agent, user_message, schemas, {"history": tool_history})

            if decision["type"] == "final":
                final_response = str(decision["text"])
                trace.append(TraceEvent(kind="final_response", detail={"text": final_response}))
                break

            if decision["type"] != "tool_call":
                raise ValueError(f"Unexpected model decision: {decision}")

            tool_name = decision["name"]
            args = decision.get("args", {})
            if tool_name not in self._tool_map:
                raise KeyError(f"Tool '{tool_name}' is not registered on agent '{self.agent.name}'.")

            trace.append(TraceEvent(kind="tool_call", detail={"name": tool_name, "args": args}))
            output = self._tool_map[tool_name](**args)
            trace.append(TraceEvent(kind="tool_result", detail={"name": tool_name, "result": output}))
            tool_history.append({"name": tool_name, "args": args, "result": output})

        if self.agent.output_key:
            state[self.agent.output_key] = final_response

        return {
            "agent": self.agent.name,
            "response": final_response,
            "trace": trace,
            "session_state": state,
        }
