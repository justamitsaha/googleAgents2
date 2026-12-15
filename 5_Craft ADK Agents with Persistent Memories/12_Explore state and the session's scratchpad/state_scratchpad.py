"""Offline model of ADK session.state templating, prefix scopes, EventActions, and Context objects."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


_TEMPLATE_VAR_RE = re.compile(r"\{([a-zA-Z0-9_:]+)\}")


@dataclass(frozen=True)
class EventActions:
    """Actions attached to an Event, including explicit state mutations."""

    state_delta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Event:
    """Single session event carrying optional state_delta actions."""

    invocation_id: str
    author: str
    actions: EventActions = field(default_factory=EventActions)
    timestamp: float = field(default_factory=time.time)
    content: str | None = None


@dataclass
class Session:
    """ADK Session holding composed scratchpad state and event history."""

    id: str
    app_name: str
    user_id: str
    state: dict[str, Any] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)


class StateAwareSessionService:
    """Async SessionService routing state keys by prefix: (none), user:, app:, temp:."""

    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str, str], Session] = {}
        self._user_states: dict[tuple[str, str], dict[str, Any]] = {}
        self._app_states: dict[str, dict[str, Any]] = {}

    def _apply_delta(self, app_name: str, user_id: str, session_state: dict[str, Any], delta: dict[str, Any]) -> None:
        user_bucket = self._user_states.setdefault((app_name, user_id), {})
        app_bucket = self._app_states.setdefault(app_name, {})
        for key, value in delta.items():
            if key.startswith("temp:"):
                # Temporary invocation state is never persisted across turns
                continue
            if key.startswith("user:"):
                user_bucket[key] = value
            elif key.startswith("app:"):
                app_bucket[key] = value
            else:
                session_state[key] = value

    def _compose_state(self, app_name: str, user_id: str, session_state: dict[str, Any]) -> dict[str, Any]:
        composed: dict[str, Any] = {}
        composed.update(self._app_states.get(app_name, {}))
        composed.update(self._user_states.get((app_name, user_id), {}))
        composed.update(session_state)
        return composed

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str | None = None,
        state: dict[str, Any] | None = None,
    ) -> Session:
        """Create a Session, merging initial app:/user:/session state while dropping temp: keys."""
        sid = session_id or f"sess-{uuid.uuid4().hex[:8]}"
        key = (app_name, user_id, sid)
        if key in self._sessions:
            raise ValueError(f"Session already exists: {key}")

        local_state: dict[str, Any] = {}
        if state:
            self._apply_delta(app_name, user_id, local_state, state)

        composed = self._compose_state(app_name, user_id, local_state)
        session = Session(id=sid, app_name=app_name, user_id=user_id, state=composed)
        self._sessions[key] = session
        return session

    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
    ) -> Session | None:
        """Retrieve a session with freshly composed app:/user:/session state."""
        key = (app_name, user_id, session_id)
        stored = self._sessions.get(key)
        if stored is None:
            return None
        local_only = {
            k: v for k, v in stored.state.items() if not k.startswith(("app:", "user:", "temp:"))
        }
        stored.state = self._compose_state(app_name, user_id, local_only)
        return stored

    async def append_event(self, session: Session, event: Event) -> Event:
        """Append event and apply EventActions.state_delta atomically."""
        key = (session.app_name, session.user_id, session.id)
        if key not in self._sessions:
            raise KeyError(f"Session not found: {key}")
        stored = self._sessions[key]
        stored.events.append(event)

        local_only = {
            k: v for k, v in stored.state.items() if not k.startswith(("app:", "user:", "temp:"))
        }
        if event.actions.state_delta:
            self._apply_delta(session.app_name, session.user_id, local_only, event.actions.state_delta)
        stored.state = self._compose_state(session.app_name, session.user_id, local_only)
        session.state = dict(stored.state)
        return event


class TrackedState(dict):
    """Mutable dictionary view capturing invocation writes into an explicit state_delta."""

    def __init__(self, initial: dict[str, Any]) -> None:
        super().__init__(initial)
        self.delta: dict[str, Any] = {}

    def __setitem__(self, key: str, value: Any) -> None:
        super().__setitem__(key, value)
        self.delta[key] = value


@dataclass
class _InvocationContext:
    """Shared base for CallbackContext and ToolContext during a single invocation."""

    state: TrackedState


class CallbackContext(_InvocationContext):
    """Passed to agent lifecycle callbacks (on_before_agent_call / on_after_agent_call)."""


class ToolContext(_InvocationContext):
    """Passed to tools needing direct scratchpad read/write access."""


CallbackFn = Callable[[CallbackContext], None]
ToolFn = Callable[[ToolContext], str]


class LlmAgent:
    """Models ADK {key} instruction templating, output_key, callbacks, and tool execution."""

    def __init__(
        self,
        name: str,
        model: str = "gemini-flash-latest",
        instruction: str = "",
        output_key: str | None = None,
        on_before_agent_call: CallbackFn | None = None,
        on_after_agent_call: CallbackFn | None = None,
        tools: list[ToolFn] | None = None,
        responder: Callable[[str], str] | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.instruction = instruction
        self.output_key = output_key
        self.on_before_agent_call = on_before_agent_call
        self.on_after_agent_call = on_after_agent_call
        self.tools = list(tools or [])
        self.responder = responder

    def render_instruction(self, state: dict[str, Any]) -> str:
        """Substitute {key} placeholders from session state or raise KeyError if missing."""

        def _replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            if var_name not in state:
                raise KeyError(f"Missing session.state key for template: {{{var_name}}}")
            return str(state[var_name])

        return _TEMPLATE_VAR_RE.sub(_replace, self.instruction)

    async def run_invocation(
        self,
        session_service: StateAwareSessionService,
        session: Session,
        invocation_id: str | None = None,
    ) -> dict[str, Any]:
        """Run callbacks -> template instruction -> tools -> response -> append_event commit."""
        inv_id = invocation_id or f"inv-{uuid.uuid4().hex[:6]}"
        tracked = TrackedState(session.state)
        cb_ctx = CallbackContext(state=tracked)
        tool_ctx = ToolContext(state=tracked)

        if self.on_before_agent_call:
            self.on_before_agent_call(cb_ctx)

        tool_outputs: list[str] = [tool(tool_ctx) for tool in self.tools]
        rendered_instruction = self.render_instruction(tracked)

        if self.responder:
            reply = self.responder(rendered_instruction)
        elif tool_outputs:
            reply = f"{rendered_instruction} | tools={'; '.join(tool_outputs)}"
        else:
            reply = rendered_instruction

        if self.output_key:
            tracked[self.output_key] = reply
        if self.on_after_agent_call:
            self.on_after_agent_call(cb_ctx)

        event = Event(
            invocation_id=inv_id,
            author=self.name,
            actions=EventActions(state_delta=dict(tracked.delta)),
            content=reply,
        )
        await session_service.append_event(session, event)
        return {
            "reply": reply,
            "rendered_instruction": rendered_instruction,
            "invocation_saw_temp": {k: v for k, v in tracked.items() if k.startswith("temp:")},
        }
