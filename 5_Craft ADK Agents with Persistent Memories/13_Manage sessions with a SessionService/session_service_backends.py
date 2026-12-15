"""Offline models of ADK SessionService backends (InMemory, SQLite Database, VertexAi) & Runner."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class EventActions:
    """State delta metadata attached to a Session Event."""

    state_delta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Event:
    """Recorded interaction inside a Session."""

    author: str
    content: str
    actions: EventActions = field(default_factory=EventActions)
    timestamp: float = field(default_factory=time.time)


@dataclass
class Session:
    """Conversation thread managed by a SessionService."""

    id: str
    app_name: str
    user_id: str
    state: dict[str, Any] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)
    last_update_time: float = field(default_factory=time.time)


class SessionService(ABC):
    """Unified ADK SessionService lifecycle contract."""

    @abstractmethod
    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        """Start a new conversation thread."""

    @abstractmethod
    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
    ) -> Session | None:
        """Resume an existing thread or return None."""

    @abstractmethod
    async def list_sessions(self, *, app_name: str, user_id: str) -> list[Session]:
        """List active threads for (app_name, user_id)."""

    @abstractmethod
    async def append_event(self, session: Session, event: Event) -> Event:
        """Persist event, apply state_delta, and advance last_update_time."""

    @abstractmethod
    async def delete_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
    ) -> None:
        """Clean up session and its associated events."""


class InMemorySessionService(SessionService):
    """RAM-backed session service (zero external deps, data lost on restart)."""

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
        sid = session_id or f"mem-{uuid.uuid4().hex[:8]}"
        key = (app_name, user_id, sid)
        if key in self._sessions:
            raise ValueError(f"Session already exists: {key}")
        sess = Session(id=sid, app_name=app_name, user_id=user_id, state=dict(state or {}))
        self._sessions[key] = sess
        return sess

    async def get_session(self, *, app_name: str, user_id: str, session_id: str) -> Session | None:
        return self._sessions.get((app_name, user_id, session_id))

    async def list_sessions(self, *, app_name: str, user_id: str) -> list[Session]:
        return [
            sess
            for (app, usr, _), sess in self._sessions.items()
            if app == app_name and usr == user_id
        ]

    async def append_event(self, session: Session, event: Event) -> Event:
        key = (session.app_name, session.user_id, session.id)
        if key not in self._sessions:
            raise KeyError(f"Session not found: {key}")
        stored = self._sessions[key]
        stored.events.append(event)
        if event.actions.state_delta:
            stored.state.update(event.actions.state_delta)
        stored.last_update_time = max(stored.last_update_time, event.timestamp)
        return event

    async def delete_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        key = (app_name, user_id, session_id)
        if key not in self._sessions:
            raise KeyError(f"Session not found: {key}")
        del self._sessions[key]


class DatabaseSessionService(SessionService):
    """Relational SQLite-backed service creating persistent sessions and events tables."""

    def __init__(self, db_url: str) -> None:
        self.db_url = db_url
        self.db_path = self._parse_sqlite_path(db_url)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @staticmethod
    def _parse_sqlite_path(db_url: str) -> str:
        for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
            if db_url.startswith(prefix):
                return db_url[len(prefix) :]
        raise ValueError(f"Unsupported offline db_url (expected sqlite[+aiosqlite]:///...): {db_url}")

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    app_name TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    last_update_time REAL NOT NULL,
                    PRIMARY KEY (app_name, user_id, session_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    app_name TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    author TEXT NOT NULL,
                    content TEXT NOT NULL,
                    state_delta_json TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    FOREIGN KEY (app_name, user_id, session_id)
                        REFERENCES sessions (app_name, user_id, session_id)
                        ON DELETE CASCADE
                )
                """
            )

    def inspect_table_counts(self) -> dict[str, int]:
        """Query relational sessions and events row counts directly via SQL."""
        with self._connect() as conn:
            sess_count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            evt_count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        return {"sessions": int(sess_count), "events": int(evt_count)}

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        sid = session_id or f"db-{uuid.uuid4().hex[:8]}"
        now = time.time()
        init_state = dict(state or {})
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO sessions (app_name, user_id, session_id, state_json, last_update_time) VALUES (?, ?, ?, ?, ?)",
                    (app_name, user_id, sid, json.dumps(init_state), now),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Session already exists: {(app_name, user_id, sid)}") from exc
        return Session(id=sid, app_name=app_name, user_id=user_id, state=init_state, last_update_time=now)

    async def get_session(self, *, app_name: str, user_id: str, session_id: str) -> Session | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state_json, last_update_time FROM sessions WHERE app_name=? AND user_id=? AND session_id=?",
                (app_name, user_id, session_id),
            ).fetchone()
            if row is None:
                return None
            event_rows = conn.execute(
                """
                SELECT author, content, state_delta_json, timestamp
                FROM events
                WHERE app_name=? AND user_id=? AND session_id=?
                ORDER BY event_id ASC
                """,
                (app_name, user_id, session_id),
            ).fetchall()

        events = [
            Event(
                author=r[0],
                content=r[1],
                actions=EventActions(state_delta=json.loads(r[2])),
                timestamp=float(r[3]),
            )
            for r in event_rows
        ]
        return Session(
            id=session_id,
            app_name=app_name,
            user_id=user_id,
            state=json.loads(row[0]),
            events=events,
            last_update_time=float(row[1]),
        )

    async def list_sessions(self, *, app_name: str, user_id: str) -> list[Session]:
        with self._connect() as conn:
            ids = conn.execute(
                "SELECT session_id FROM sessions WHERE app_name=? AND user_id=? ORDER BY last_update_time ASC",
                (app_name, user_id),
            ).fetchall()
        results: list[Session] = []
        for (sid,) in ids:
            sess = await self.get_session(app_name=app_name, user_id=user_id, session_id=sid)
            if sess is not None:
                results.append(sess)
        return results

    async def append_event(self, session: Session, event: Event) -> Event:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state_json, last_update_time FROM sessions WHERE app_name=? AND user_id=? AND session_id=?",
                (session.app_name, session.user_id, session.id),
            ).fetchone()
            if row is None:
                raise KeyError(f"Session not found: {(session.app_name, session.user_id, session.id)}")

            persisted_state = json.loads(row[0])
            if event.actions.state_delta:
                persisted_state.update(event.actions.state_delta)
            new_ts = max(float(row[1]), event.timestamp)

            conn.execute(
                """
                INSERT INTO events (app_name, user_id, session_id, author, content, state_delta_json, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.app_name,
                    session.user_id,
                    session.id,
                    event.author,
                    event.content,
                    json.dumps(event.actions.state_delta),
                    event.timestamp,
                ),
            )
            conn.execute(
                "UPDATE sessions SET state_json=?, last_update_time=? WHERE app_name=? AND user_id=? AND session_id=?",
                (json.dumps(persisted_state), new_ts, session.app_name, session.user_id, session.id),
            )

        session.events.append(event)
        session.state = persisted_state
        session.last_update_time = new_ts
        return event

    async def delete_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM sessions WHERE app_name=? AND user_id=? AND session_id=?",
                (app_name, user_id, session_id),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Session not found: {(app_name, user_id, session_id)}")


class VertexAiSessionService(SessionService):
    """Managed Agent Platform SessionService bound to GCP project, GCS bucket, and Agent Runtime ID."""

    def __init__(
        self,
        *,
        project: str,
        location: str,
        staging_bucket: str,
        reasoning_engine_id: str,
    ) -> None:
        if not project or not project.strip():
            raise ValueError("GCP project is required for VertexAiSessionService")
        if not staging_bucket.startswith("gs://"):
            raise ValueError("Valid gs:// GCS staging_bucket is required for VertexAiSessionService")
        if not reasoning_engine_id or not reasoning_engine_id.strip():
            raise ValueError("Agent Runtime reasoning_engine_id is required for VertexAiSessionService")

        self.project = project
        self.location = location
        self.staging_bucket = staging_bucket
        self.reasoning_engine_id = reasoning_engine_id
        self.runtime_resource = (
            f"projects/{project}/locations/{location}/reasoningEngines/{reasoning_engine_id}"
        )
        self._store: dict[str, Session] = {}

    def _resource_key(self, app_name: str, user_id: str, session_id: str) -> str:
        return f"{self.runtime_resource}/sessions/{app_name}:{user_id}:{session_id}"

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        sid = session_id or f"vtx-{uuid.uuid4().hex[:8]}"
        key = self._resource_key(app_name, user_id, sid)
        if key in self._store:
            raise ValueError(f"Session already exists at {key}")
        sess = Session(id=sid, app_name=app_name, user_id=user_id, state=dict(state or {}))
        self._store[key] = sess
        return sess

    async def get_session(self, *, app_name: str, user_id: str, session_id: str) -> Session | None:
        return self._store.get(self._resource_key(app_name, user_id, session_id))

    async def list_sessions(self, *, app_name: str, user_id: str) -> list[Session]:
        prefix = f"{self.runtime_resource}/sessions/{app_name}:{user_id}:"
        return [sess for key, sess in self._store.items() if key.startswith(prefix)]

    async def append_event(self, session: Session, event: Event) -> Event:
        key = self._resource_key(session.app_name, session.user_id, session.id)
        if key not in self._store:
            raise KeyError(f"Session not found at {key}")
        stored = self._store[key]
        stored.events.append(event)
        if event.actions.state_delta:
            stored.state.update(event.actions.state_delta)
        stored.last_update_time = max(stored.last_update_time, event.timestamp)
        return event

    async def delete_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        key = self._resource_key(app_name, user_id, session_id)
        if key not in self._store:
            raise KeyError(f"Session not found at {key}")
        del self._store[key]


AgentHandler = Callable[[str, Session], tuple[str, dict[str, Any]]]


class Runner:
    """Implements the 7-step conversation lifecycle over any injected SessionService."""

    def __init__(self, app_name: str, session_service: SessionService, agent_fn: AgentHandler) -> None:
        self.app_name = app_name
        self.session_service = session_service
        self.agent_fn = agent_fn

    async def run_turn(
        self,
        *,
        user_id: str,
        user_message: str,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute Steps 1-6: start/resume -> get context -> agent -> Event -> append_event."""
        session: Session | None = None
        if session_id:
            session = await self.session_service.get_session(
                app_name=self.app_name, user_id=user_id, session_id=session_id
            )
        if session is None:
            session = await self.session_service.create_session(
                app_name=self.app_name, user_id=user_id, session_id=session_id
            )

        await self.session_service.append_event(
            session,
            Event(author="user", content=user_message),
        )
        reply_text, state_delta = self.agent_fn(user_message, session)
        await self.session_service.append_event(
            session,
            Event(
                author="agent",
                content=reply_text,
                actions=EventActions(state_delta=state_delta),
            ),
        )
        return {
            "session_id": session.id,
            "reply": reply_text,
            "state": dict(session.state),
            "event_count": len(session.events),
            "last_update_time": session.last_update_time,
        }

    async def close_session(self, *, user_id: str, session_id: str) -> None:
        """Execute Step 7: clean up finished session."""
        await self.session_service.delete_session(
            app_name=self.app_name, user_id=user_id, session_id=session_id
        )
