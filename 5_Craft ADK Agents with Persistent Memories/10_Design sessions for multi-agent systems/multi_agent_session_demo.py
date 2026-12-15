"""Side-by-side demo comparing Shared Unified History vs Separate Individual Histories."""

from __future__ import annotations

import json
from typing import Any

from multi_agent_sessions import (
    A2AMessage,
    A2APeerEndpoint,
    AgentAsTool,
    LlmAgent,
    Session,
    SessionEvent,
    build_llm_context,
)


def _research_steps(prompt: str, _session: Session, _state: dict[str, Any]) -> tuple[list[SessionEvent], str]:
    steps = [
        SessionEvent("researcher", "model", "tool_call", f"search_docs('{prompt}')"),
        SessionEvent("researcher", "user", "tool_output", "Found: 99.95% SLA, EUR pricing"),
    ]
    return steps, "Research findings: 99.95% SLA with EUR billing support."


def _writer_steps(prompt: str, _session: Session, state: dict[str, Any]) -> tuple[list[SessionEvent], str]:
    prior = state.get("research_notes", prompt)
    draft_thought = SessionEvent("writer", "model", "reasoning", "Synthesizing bullet summary")
    return [draft_thought], f"Executive Brief -> {prior}"


def _audit_steps(payload: str, _session: Session, _state: dict[str, Any]) -> tuple[list[SessionEvent], str]:
    steps = [
        SessionEvent("auditor", "model", "tool_call", "query_internal_ledger(inv=4401)"),
        SessionEvent("auditor", "user", "tool_output", "Ledger check OK"),
    ]
    return steps, f"Verified compliance for {payload}"


def run_demo() -> dict[str, object]:
    """Run shared sub_agents delegation alongside black-box AgentAsTool and A2A peers."""
    # Pattern 1: Shared Unified History (ADK sub_agents + output_key)
    researcher = LlmAgent(name="researcher", output_key="research_notes", handler=_research_steps)
    writer = LlmAgent(name="writer", output_key="brief", handler=_writer_steps)
    root_agent = LlmAgent(name="coordinator", sub_agents=[researcher, writer])

    shared_session = Session(session_id="shared-01")
    shared_output = root_agent.run_shared_delegation(shared_session, "Enterprise SLA overview")

    # Context projection filters/labels without mutating unabridged session history
    filtered_context = build_llm_context(shared_session, authors={"user", "writer"}, label_speakers=True)

    # Pattern 2: Separate Individual Histories (AgentAsTool + A2A)
    orchestrator_session = Session(session_id="orch-01")
    orchestrator_session.append("user", "user", "user_input", "Check enterprise SLA and audit invoice 4401")

    specialist_tool = AgentAsTool(LlmAgent(name="researcher", handler=_research_steps))
    tool_output = specialist_tool.invoke(orchestrator_session, "orchestrator", "Enterprise SLA overview")

    a2a_peer = A2APeerEndpoint(LlmAgent(name="auditor", handler=_audit_steps))
    a2a_reply = a2a_peer.handle_message(A2AMessage(sender="orchestrator", task="verify_invoice", payload="INV-4401"))
    orchestrator_session.append("auditor", "user", "a2a_response", a2a_reply.final_output)

    return {
        "shared_session_event_count": len(shared_session.events),
        "shared_session_state": dict(shared_session.state),
        "shared_output": shared_output,
        "filtered_context_count": len(filtered_context),
        "orch_session_event_count": len(orchestrator_session.events),
        "tool_private_event_count": len(specialist_tool.private_session.events),
        "a2a_private_event_count": len(a2a_peer.private_session.events),
        "tool_output": tool_output,
        "a2a_output": a2a_reply.final_output,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
