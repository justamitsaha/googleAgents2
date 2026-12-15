"""Offline models of Shared Unified History vs Separate Individual Histories in multi-agent systems."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class SessionEvent:
    """Single chronological interaction entry stored inside a session."""

    author: str
    role: str
    event_type: str
    content: str


@dataclass
class Session:
    """Persistent transcript (events) and working memory (state)."""

    session_id: str
    events: list[SessionEvent] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)

    def append(self, author: str, role: str, event_type: str, content: str) -> SessionEvent:
        """Append one event in chronological order."""
        event = SessionEvent(author=author, role=role, event_type=event_type, content=content)
        self.events.append(event)
        return event


def build_llm_context(
    session: Session,
    authors: set[str] | None = None,
    label_speakers: bool = True,
    preamble: str | None = None,
) -> list[dict[str, str]]:
    """Construct single-turn LLM context without mutating unabridged session history."""
    context: list[dict[str, str]] = []
    if preamble:
        context.append({"role": "system", "text": preamble})

    for evt in session.events:
        if authors is not None and evt.author not in authors:
            continue
        text = f"[{evt.author}] {evt.content}" if label_speakers else evt.content
        context.append({"role": evt.role, "text": text})
    return context


StepRunner = Callable[[str, Session, dict[str, Any]], tuple[list[SessionEvent], str]]


class LlmAgent:
    """Offline counterpart to google.adk.agents.LlmAgent supporting sub_agents and output_key."""

    def __init__(
        self,
        name: str,
        instruction: str = "",
        output_key: str | None = None,
        sub_agents: list[LlmAgent] | None = None,
        handler: StepRunner | None = None,
    ) -> None:
        self.name = name
        self.instruction = instruction
        self.output_key = output_key
        self.sub_agents = list(sub_agents or [])
        self.handler = handler
        self._validate_unique_output_keys()

    def _validate_unique_output_keys(self) -> None:
        seen: set[str] = set()
        for sub in self.sub_agents:
            if not sub.output_key:
                continue
            if sub.output_key in seen:
                raise ValueError(f"Duplicate output_key across sibling sub_agents: {sub.output_key}")
            seen.add(sub.output_key)

    def run_shared_delegation(self, session: Session, user_input: str) -> str:
        """Pattern 1: Delegate across sub_agents sharing the single unified root session."""
        session.append(author="user", role="user", event_type="user_input", content=user_input)
        session.append(
            author=self.name,
            role="model",
            event_type="delegation",
            content=f"Delegating task across {[s.name for s in self.sub_agents]}",
        )

        final_output = ""
        for sub in self.sub_agents:
            intermediary, sub_output = _execute_agent_steps(sub, user_input, session)
            for evt in intermediary:
                session.events.append(evt)
            session.append(author=sub.name, role="model", event_type="agent_response", content=sub_output)
            if sub.output_key:
                session.state[sub.output_key] = sub_output
            final_output = sub_output

        return final_output


def _execute_agent_steps(agent: LlmAgent, prompt: str, session: Session) -> tuple[list[SessionEvent], str]:
    if agent.handler is not None:
        return agent.handler(prompt, session, session.state)
    step = SessionEvent(
        author=agent.name,
        role="model",
        event_type="reasoning",
        content=f"{agent.name} processed: {prompt}",
    )
    return [step], f"{agent.name} completed {prompt}"


class AgentAsTool:
    """Pattern 2a: Encapsulate a specialist agent behind a tool interface with private history."""

    def __init__(self, agent: LlmAgent, session_id: str | None = None) -> None:
        self.agent = agent
        self.private_session = Session(session_id=session_id or f"priv-{agent.name}")

    def invoke(self, caller_session: Session, caller_name: str, tool_input: str) -> str:
        """Run specialist strictly inside its private session; return final output only."""
        caller_session.append(
            author=caller_name,
            role="model",
            event_type="tool_call",
            content=f"AgentAsTool({self.agent.name}): {tool_input}",
        )

        self.private_session.append(author=caller_name, role="user", event_type="tool_input", content=tool_input)
        intermediary, final_output = _execute_agent_steps(self.agent, tool_input, self.private_session)
        for evt in intermediary:
            self.private_session.events.append(evt)
        self.private_session.append(
            author=self.agent.name,
            role="model",
            event_type="agent_response",
            content=final_output,
        )

        caller_session.append(
            author=self.agent.name,
            role="user",
            event_type="tool_output",
            content=final_output,
        )
        return final_output


@dataclass(frozen=True)
class A2AMessage:
    """Explicit inter-agent protocol request."""

    sender: str
    task: str
    payload: str


@dataclass(frozen=True)
class A2AResponse:
    """Explicit self-contained inter-agent reply concealing internal reasoning."""

    sender: str
    final_output: str
    status: str = "completed"


class A2APeerEndpoint:
    """Pattern 2b: Autonomous black-box agent maintaining its own private session over A2A."""

    def __init__(self, agent: LlmAgent, session_id: str | None = None) -> None:
        self.agent = agent
        self.private_session = Session(session_id=session_id or f"a2a-{agent.name}")

    def handle_message(self, message: A2AMessage) -> A2AResponse:
        """Process A2A request internally and return only the self-contained final output."""
        self.private_session.append(
            author=message.sender,
            role="user",
            event_type="a2a_request",
            content=f"{message.task}: {message.payload}",
        )
        intermediary, final_output = _execute_agent_steps(self.agent, message.payload, self.private_session)
        for evt in intermediary:
            self.private_session.events.append(evt)
        self.private_session.append(
            author=self.agent.name,
            role="model",
            event_type="a2a_response",
            content=final_output,
        )
        return A2AResponse(sender=self.agent.name, final_output=final_output)
