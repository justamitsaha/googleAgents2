"""Offline model of Session (Events + Working State), Gemini contents format, and stateless persistence."""

from __future__ import annotations

import json
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


VALID_GEMINI_ROLES = frozenset({"user", "model"})
VALID_EVENT_TYPES = frozenset({"user_input", "agent_response", "tool_call", "tool_output"})


@dataclass(frozen=True)
class SessionEvent:
    """Single chronological event inside a session."""

    event_type: str
    role: str
    parts: list[dict[str, Any]]

    def __post_init__(self) -> None:
        if self.event_type not in VALID_EVENT_TYPES:
            raise ValueError(f"Unsupported event_type: {self.event_type}")
        if self.role not in VALID_GEMINI_ROLES:
            raise ValueError(f"Unsupported Gemini role: {self.role}")
        if not self.parts:
            raise ValueError("parts must contain at least one content part")

    def to_gemini_content(self) -> dict[str, Any]:
        """Project this event into the Gemini API {role, parts} dictionary shape."""
        return {"role": self.role, "parts": list(self.parts)}


@dataclass
class Session:
    """Self-contained conversation record scoped to one user_id."""

    session_id: str
    user_id: str
    events: list[SessionEvent] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)

    def append_event(self, event: SessionEvent) -> None:
        """Append a validated event to the chronological log."""
        self.events.append(event)

    def to_gemini_contents(self) -> list[dict[str, Any]]:
        """Render the full accumulated history for client.models.generate_content."""
        return [event.to_gemini_content() for event in self.events]


class SessionStore(ABC):
    """Persistence contract separating stateless workers from session durability."""

    @abstractmethod
    def create_session(self, user_id: str, session_id: str | None = None) -> Session:
        """Create and persist a new session for user_id."""

    @abstractmethod
    def load_session(self, session_id: str) -> Session:
        """Load an existing session by ID or raise KeyError."""

    @abstractmethod
    def save_session(self, session: Session) -> None:
        """Persist updated events and working state."""


class InMemorySessionStore(SessionStore):
    """Ephemeral store suitable only for single-process local development."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create_session(self, user_id: str, session_id: str | None = None) -> Session:
        sid = session_id or f"mem-{uuid.uuid4().hex[:8]}"
        if sid in self._sessions:
            raise ValueError(f"Session already exists: {sid}")
        sess = Session(session_id=sid, user_id=user_id)
        self._sessions[sid] = sess
        return sess

    def load_session(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            raise KeyError(f"Session not found: {session_id}")
        raw = self._sessions[session_id]
        # Return detached copy so callers behave like remote/persistent hydration
        return Session(
            session_id=raw.session_id,
            user_id=raw.user_id,
            events=[SessionEvent(e.event_type, e.role, list(e.parts)) for e in raw.events],
            state=dict(raw.state),
        )

    def save_session(self, session: Session) -> None:
        if session.session_id not in self._sessions:
            raise KeyError(f"Session not found: {session.session_id}")
        self._sessions[session.session_id] = Session(
            session_id=session.session_id,
            user_id=session.user_id,
            events=[SessionEvent(e.event_type, e.role, list(e.parts)) for e in session.events],
            state=dict(session.state),
        )


class JsonFileSessionStore(SessionStore):
    """Durable file-backed store simulating DB / managed Sessions across stateless restarts."""

    def __init__(self, file_path: Path | str) -> None:
        self.path = Path(file_path)

    def _read_all(self) -> dict[str, dict[str, Any]]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write_all(self, data: dict[str, dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def create_session(self, user_id: str, session_id: str | None = None) -> Session:
        data = self._read_all()
        sid = session_id or f"db-{uuid.uuid4().hex[:8]}"
        if sid in data:
            raise ValueError(f"Session already exists: {sid}")
        sess = Session(session_id=sid, user_id=user_id)
        data[sid] = self._serialize(sess)
        self._write_all(data)
        return sess

    def load_session(self, session_id: str) -> Session:
        data = self._read_all()
        if session_id not in data:
            raise KeyError(f"Session not found: {session_id}")
        rec = data[session_id]
        return Session(
            session_id=rec["session_id"],
            user_id=rec["user_id"],
            events=[SessionEvent(**evt) for evt in rec["events"]],
            state=dict(rec["state"]),
        )

    def save_session(self, session: Session) -> None:
        data = self._read_all()
        if session.session_id not in data:
            raise KeyError(f"Session not found: {session.session_id}")
        data[session.session_id] = self._serialize(session)
        self._write_all(data)

    @staticmethod
    def _serialize(session: Session) -> dict[str, Any]:
        return {
            "session_id": session.session_id,
            "user_id": session.user_id,
            "events": [asdict(e) for e in session.events],
            "state": session.state,
        }


class _ModelsEndpoint:
    """Mirrors client.models.generate_content(model=..., contents=...) while capturing payloads."""

    def __init__(self) -> None:
        self.recorded_requests: list[dict[str, Any]] = []

    def generate_content(self, model: str, contents: list[dict[str, Any]]) -> dict[str, Any]:
        """Accept full conversation contents and synthesize a deterministic reply."""
        self.recorded_requests.append({"model": model, "contents": list(contents)})
        last_user_text = ""
        for entry in reversed(contents):
            if entry["role"] == "user":
                first_part = entry["parts"][0]
                if "text" in first_part:
                    last_user_text = first_part["text"]
                    break

        lowered = last_user_text.lower()
        if "capital of france" in lowered:
            text = "The capital of France is Paris."
        elif "population" in lowered and any(
            "paris" in str(part.get("text", "")).lower()
            for item in contents
            for part in item["parts"]
        ):
            text = "Paris has roughly 2.1 million residents in the city proper."
        elif lowered.startswith("add "):
            item = last_user_text[4:].strip()
            text = f"Added {item} to your cart."
        else:
            text = f"Processed turn with {len(contents)} content items."

        return {"role": "model", "parts": [{"text": text}], "text": text}


class MockGeminiClient:
    """Drop-in offline stand-in matching client.models.generate_content(...)."""

    def __init__(self) -> None:
        self.models = _ModelsEndpoint()


class StatelessAgentRunner:
    """Stateless worker retaining zero RAM state between requests."""

    def __init__(self, store: SessionStore, client: MockGeminiClient | None = None, model: str = "gemini-2.5-flash") -> None:
        self.store = store
        self.client = client or MockGeminiClient()
        self.model = model

    def run_turn(self, session_id: str, user_message: str) -> dict[str, Any]:
        """Load session, replay full history to Gemini, mutate state if needed, and persist."""
        session = self.store.load_session(session_id)
        session.append_event(
            SessionEvent(event_type="user_input", role="user", parts=[{"text": user_message}])
        )

        # Simulate tool execution + working-memory scratchpad mutation on cart commands
        if user_message.lower().startswith("add "):
            item = user_message[4:].strip()
            session.append_event(
                SessionEvent(
                    event_type="tool_call",
                    role="model",
                    parts=[{"function_call": {"name": "add_to_cart", "args": {"item": item}}}],
                )
            )
            cart = list(session.state.get("cart", []))
            cart.append(item)
            session.state["cart"] = cart
            session.append_event(
                SessionEvent(
                    event_type="tool_output",
                    role="user",
                    parts=[{"function_response": {"name": "add_to_cart", "response": {"cart": list(cart)}}}],
                )
            )

        full_contents = session.to_gemini_contents()
        response = self.client.models.generate_content(model=self.model, contents=full_contents)
        session.append_event(
            SessionEvent(event_type="agent_response", role="model", parts=list(response["parts"]))
        )
        self.store.save_session(session)

        return {
            "session_id": session.session_id,
            "reply": response["text"],
            "sent_contents_count": len(full_contents),
            "total_events": len(session.events),
            "state": dict(session.state),
        }
