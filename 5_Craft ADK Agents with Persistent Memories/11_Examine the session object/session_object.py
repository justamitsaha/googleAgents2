"""Offline ADK-faithful model of Session, Event, and async InMemorySessionService."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Event:
    """Chronological interaction event stored inside a Session."""

    author: str
    event_type: str
    content: str
    state_delta: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class Session:
    """Mirrors google.adk.sessions.Session properties for one chat thread."""

    id: str
    app_name: str
    user_id: str
    state: dict[str, Any] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)
    last_update_time: float = field(default_factory=time.time)


class InMemorySessionService:
    """Async SessionService storing Session threads keyed by (app_name, user_id, session_id)."""

    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str, str], Session] = {}

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        """Provision a new Session thread with optional initial scratchpad state."""
        if not app_name or not user_id:
            raise ValueError("app_name and user_id are required")
        sid = session_id or f"sess-{uuid.uuid4().hex[:8]}"
        key = (app_name, user_id, sid)
        if key in self._sessions:
            raise ValueError(f"Session already exists for {key}")

        session = Session(
            id=sid,
            app_name=app_name,
            user_id=user_id,
            state=dict(state or {}),
        )
        self._sessions[key] = session
        return session

    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
    ) -> Session | None:
        """Retrieve a session by (app_name, user_id, session_id) or return None."""
        return self._sessions.get((app_name, user_id, session_id))

    async def list_sessions(self, *, app_name: str, user_id: str) -> list[Session]:
        """List all sessions belonging to (app_name, user_id)."""
        return [
            sess
            for (app, user, _), sess in self._sessions.items()
            if app == app_name and user == user_id
        ]

    async def append_event(self, session: Session, event: Event) -> Event:
        """Append an Event, apply any state_delta, and advance last_update_time."""
        key = (session.app_name, session.user_id, session.id)
        if key not in self._sessions:
            raise KeyError(f"Session not found: {key}")
        stored = self._sessions[key]
        stored.events.append(event)
        if event.state_delta:
            stored.state.update(event.state_delta)
        stored.last_update_time = max(stored.last_update_time, event.timestamp)
        return event

    async def delete_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
    ) -> None:
        """Delete a specific session thread."""
        key = (app_name, user_id, session_id)
        if key not in self._sessions:
            raise KeyError(f"Session not found: {key}")
        del self._sessions[key]

    def __repr__(self) -> str:
        return f"InMemorySessionService(active_sessions={len(self._sessions)})"
