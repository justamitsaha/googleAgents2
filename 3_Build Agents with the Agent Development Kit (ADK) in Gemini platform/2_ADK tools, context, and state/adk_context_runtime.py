"""ADK ToolContext, prefixed session state, instruction templates, callbacks, and plugins."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass, field
from typing import Any, Callable, get_type_hints

_PY_TO_JSON = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    dict: "object",
    list: "array",
}
_TEMPLATE_KEY_RE = re.compile(r"\{([a-zA-Z0-9_:]+)(\?)?\}")


class ManagedStateView:
    """Managed state accessor recording deltas for persistence across session services."""

    def __init__(self, backing: dict[str, Any]) -> None:
        self._backing = backing
        self.deltas: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._backing.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self._backing[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self._backing[key] = value
        self.deltas[key] = value

    def __contains__(self, key: object) -> bool:
        return key in self._backing


class StateStore:
    """Stores state across app:, user:, session (unprefixed), and temp: (invocation) scopes."""

    def __init__(self) -> None:
        self.app_state: dict[str, Any] = {}
        self.user_states: dict[str, dict[str, Any]] = {}
        self.session_states: dict[str, dict[str, Any]] = {}

    def open_invocation_view(self, user_id: str, session_id: str) -> tuple[ManagedStateView, dict[str, Any]]:
        """Assemble combined read/write state view for one invocation."""
        user_bag = self.user_states.setdefault(user_id, {})
        sess_bag = self.session_states.setdefault(session_id, {})
        temp_bag: dict[str, Any] = {}
        combined: dict[str, Any] = {**self.app_state, **user_bag, **sess_bag}
        return ManagedStateView(combined), temp_bag

    def commit_invocation(
        self,
        user_id: str,
        session_id: str,
        view: ManagedStateView,
    ) -> dict[str, Any]:
        """Persist deltas by prefix; `temp:` keys are discarded when invocation ends."""
        user_bag = self.user_states.setdefault(user_id, {})
        sess_bag = self.session_states.setdefault(session_id, {})
        persisted_deltas: dict[str, Any] = {}

        for key, value in view.deltas.items():
            if key.startswith("temp:"):
                continue
            persisted_deltas[key] = value
            if key.startswith("app:"):
                self.app_state[key] = value
            elif key.startswith("user:"):
                user_bag[key] = value
            else:
                sess_bag[key] = value

        return persisted_deltas


def render_instruction(template: str, state: ManagedStateView | dict[str, Any]) -> str:
    """Substitute {key} (required) and {key?} (optional) placeholders from session state."""

    def _replace(match: re.Match[str]) -> str:
        key, optional = match.group(1), match.group(2)
        val = state.get(key)
        if val is None:
            if optional:
                return ""
            raise KeyError(f"Required state key '{{{key}}}' missing from session state.")
        return str(val)

    return _TEMPLATE_KEY_RE.sub(_replace, template)


@dataclass
class ToolActions:
    """Flow-control signals settable by a tool via tool_context.actions."""

    transfer_to_agent: str | None = None
    escalate: bool = False
    skip_summarization: bool = False


class ToolContext:
    """Injected into tools at runtime; never exposed in model-visible tool schemas."""

    def __init__(self, state: ManagedStateView, artifacts: dict[str, bytes]) -> None:
        self.state = state
        self.actions = ToolActions()
        self._artifacts = artifacts
        self._credentials: dict[str, str] = {}

    def save_artifact(self, name: str, data: bytes) -> None:
        self._artifacts[name] = data

    def load_artifact(self, name: str) -> bytes:
        if name not in self._artifacts:
            raise FileNotFoundError(f"Artifact '{name}' not found.")
        return self._artifacts[name]

    def request_credential(self, auth_config: dict[str, str]) -> None:
        provider = auth_config.get("provider", "default")
        self._credentials[provider] = f"oauth-token-for:{provider}"

    def get_auth_response(self, provider: str = "default") -> str | None:
        return self._credentials.get(provider)


@dataclass
class CallbackContext:
    """Context object delivered to agent callbacks and plugin callbacks."""

    agent_name: str
    state: ManagedStateView


@dataclass
class LlmRequest:
    """Model request inspected/modified by before_model_callback."""

    instruction: str
    user_text: str


@dataclass
class LlmResponse:
    """Model response returned directly or emitted as a short-circuit override."""

    text: str
    tool_call: dict[str, Any] | None = None


def build_tool_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    """Build tool schema from signature & docstring while hiding injected ToolContext."""
    sig = inspect.signature(fn)
    try:
        hints = get_type_hints(fn)
    except Exception:
        hints = {}

    properties: dict[str, dict[str, str]] = {}
    required: list[str] = []

    for param_name, param in sig.parameters.items():
        hint = hints.get(param_name)
        if hint is ToolContext or param_name == "tool_context":
            continue
        properties[param_name] = {"type": _PY_TO_JSON.get(hint, "string")}
        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    return {
        "name": fn.__name__,
        "description": inspect.getdoc(fn) or "",
        "parameters": {"type": "object", "properties": properties, "required": required},
    }


class BasePlugin:
    """Runner-level plugin base class. Initialized once per app; runs before agent callbacks."""

    def __init__(self, name: str) -> None:
        self.name = name

    def on_user_message(self, _message: str, _ctx: CallbackContext) -> str | None:
        return None

    def before_agent_callback(self, _ctx: CallbackContext) -> str | None:
        return None

    def after_agent_callback(self, _ctx: CallbackContext, _result: str) -> str | None:
        return None

    def before_model_callback(self, _ctx: CallbackContext, _req: LlmRequest) -> LlmResponse | None:
        return None

    def after_model_callback(self, _ctx: CallbackContext, _resp: LlmResponse) -> LlmResponse | None:
        return None

    def before_tool_callback(
        self, _tool_name: str, _tool_args: dict[str, Any], _tool_ctx: ToolContext
    ) -> dict[str, Any] | None:
        return None

    def after_tool_callback(
        self, _tool_name: str, _tool_result: dict[str, Any], _tool_ctx: ToolContext
    ) -> dict[str, Any] | None:
        return None

    def on_error(self, _error: Exception, _ctx: CallbackContext) -> str | None:
        return None


@dataclass
class GuardedAgent:
    """Agent with instruction template, tools, output_key, and 6 optional callbacks."""

    name: str
    instruction: str
    tools: list[Callable[..., Any]] = field(default_factory=list)
    output_key: str | None = None
    before_agent_callback: Callable[[CallbackContext], str | None] | None = None
    after_agent_callback: Callable[[CallbackContext, str], str | None] | None = None
    before_model_callback: Callable[[CallbackContext, LlmRequest], LlmResponse | None] | None = None
    after_model_callback: Callable[[CallbackContext, LlmResponse], LlmResponse | None] | None = None
    before_tool_callback: Callable[[str, dict[str, Any], ToolContext], dict[str, Any] | None] | None = None
    after_tool_callback: Callable[[str, dict[str, Any], ToolContext], dict[str, Any] | None] | None = None


ModelCallable = Callable[[LlmRequest, list[dict[str, Any]], list[dict[str, Any]]], LlmResponse]


class GuardedRunner:
    """Executes an agent with StateStore, ToolContext injection, callbacks, and BasePlugins."""

    def __init__(
        self,
        agent: GuardedAgent,
        model_fn: ModelCallable,
        state_store: StateStore | None = None,
        plugins: list[BasePlugin] | None = None,
    ) -> None:
        self.agent = agent
        self.model_fn = model_fn
        self.state_store = state_store or StateStore()
        self.plugins = plugins or []
        self.artifacts: dict[str, bytes] = {}
        self._tool_map = {fn.__name__: fn for fn in agent.tools}

    def _run_before_agent(self, cb_ctx: CallbackContext) -> str | None:
        for plugin in self.plugins:
            override = plugin.before_agent_callback(cb_ctx)
            if override is not None:
                return override
        if self.agent.before_agent_callback:
            return self.agent.before_agent_callback(cb_ctx)
        return None

    def _run_before_model(self, cb_ctx: CallbackContext, req: LlmRequest) -> LlmResponse | None:
        for plugin in self.plugins:
            override = plugin.before_model_callback(cb_ctx, req)
            if override is not None:
                return override
        if self.agent.before_model_callback:
            return self.agent.before_model_callback(cb_ctx, req)
        return None

    def _run_before_tool(
        self, tool_name: str, args: dict[str, Any], tool_ctx: ToolContext
    ) -> dict[str, Any] | None:
        for plugin in self.plugins:
            override = plugin.before_tool_callback(tool_name, args, tool_ctx)
            if override is not None:
                return override
        if self.agent.before_tool_callback:
            return self.agent.before_tool_callback(tool_name, args, tool_ctx)
        return None

    def _invoke_tool(
        self,
        tool_name: str,
        args: dict[str, Any],
        tool_ctx: ToolContext,
    ) -> dict[str, Any]:
        fn = self._tool_map[tool_name]
        sig = inspect.signature(fn)
        call_kwargs = dict(args)
        if "tool_context" in sig.parameters:
            call_kwargs["tool_context"] = tool_ctx
        result = fn(**call_kwargs)
        for plugin in self.plugins:
            override = plugin.after_tool_callback(tool_name, result, tool_ctx)
            if override is not None:
                return override
        if self.agent.after_tool_callback:
            override = self.agent.after_tool_callback(tool_name, result, tool_ctx)
            if override is not None:
                return override
        return result

    def run(
        self,
        user_id: str,
        session_id: str,
        user_message: str,
        max_turns: int = 4,
    ) -> dict[str, Any]:
        state_view, _temp = self.state_store.open_invocation_view(user_id, session_id)
        cb_ctx = CallbackContext(agent_name=self.agent.name, state=state_view)
        tool_ctx = ToolContext(state=state_view, artifacts=self.artifacts)
        schemas = [build_tool_schema(fn) for fn in self.agent.tools]

        for plugin in self.plugins:
            msg_override = plugin.on_user_message(user_message, cb_ctx)
            if msg_override is not None:
                self.state_store.commit_invocation(user_id, session_id, state_view)
                return {"response": msg_override, "short_circuited_by": f"plugin:{plugin.name}", "actions": tool_ctx.actions}

        agent_override = self._run_before_agent(cb_ctx)
        if agent_override is not None:
            self.state_store.commit_invocation(user_id, session_id, state_view)
            return {"response": agent_override, "short_circuited_by": "before_agent", "actions": tool_ctx.actions}

        tool_history: list[dict[str, Any]] = []
        final_text = ""

        try:
            for _turn in range(max_turns):
                rendered_instruction = render_instruction(self.agent.instruction, state_view)
                req = LlmRequest(instruction=rendered_instruction, user_text=user_message)
                resp = self._run_before_model(cb_ctx, req)
                if resp is None:
                    resp = self.model_fn(req, schemas, tool_history)
                    for plugin in self.plugins:
                        mod = plugin.after_model_callback(cb_ctx, resp)
                        if mod is not None:
                            resp = mod
                            break
                    if self.agent.after_model_callback:
                        mod = self.agent.after_model_callback(cb_ctx, resp)
                        if mod is not None:
                            resp = mod

                if resp.tool_call is None:
                    final_text = resp.text
                    break

                tool_name = resp.tool_call["name"]
                tool_args = resp.tool_call.get("args", {})
                tool_res = self._run_before_tool(tool_name, tool_args, tool_ctx)
                if tool_res is None:
                    tool_res = self._invoke_tool(tool_name, tool_args, tool_ctx)
                tool_history.append({"name": tool_name, "args": tool_args, "result": tool_res})
        except Exception as exc:
            for plugin in self.plugins:
                synthetic = plugin.on_error(exc, cb_ctx)
                if synthetic is not None:
                    final_text = synthetic
                    break
            else:
                raise

        for plugin in self.plugins:
            after_override = plugin.after_agent_callback(cb_ctx, final_text)
            if after_override is not None:
                final_text = after_override
                break
        if self.agent.after_agent_callback:
            after_override = self.agent.after_agent_callback(cb_ctx, final_text)
            if after_override is not None:
                final_text = after_override

        if self.agent.output_key:
            state_view[self.agent.output_key] = final_text

        persisted_deltas = self.state_store.commit_invocation(user_id, session_id, state_view)
        return {
            "response": final_text,
            "persisted_deltas": persisted_deltas,
            "actions": tool_ctx.actions,
            "tool_history": tool_history,
        }
