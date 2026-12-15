"""Unit tests mapped 1-to-1 to specs/multi-agent-sessions.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from multi_agent_session_demo import (  # noqa: E402
    _audit_steps,
    _research_steps,
    _writer_steps,
    run_demo,
)
from multi_agent_sessions import (  # noqa: E402
    A2AMessage,
    A2APeerEndpoint,
    AgentAsTool,
    LlmAgent,
    Session,
    build_llm_context,
)


class MultiAgentSessionTests(unittest.TestCase):
    """Offline verification of shared unified vs separate individual session histories."""

    def test_scenario_session_history_vs_filtered_labeled_context(self) -> None:
        session = Session(session_id="s-ctx")
        session.append("user", "user", "user_input", "Summarize SLA")
        session.append("researcher", "model", "tool_call", "fetch_sla()")
        session.append("writer", "model", "agent_response", "SLA is 99.95%")

        ctx = build_llm_context(session, authors={"user", "researcher"}, label_speakers=True)
        self.assertEqual(len(session.events), 3)
        self.assertEqual(len(ctx), 2)
        self.assertEqual(ctx[1]["text"], "[researcher] fetch_sla()")

    def test_scenario_shared_unified_history_with_sub_agents_and_output_key(self) -> None:
        researcher = LlmAgent("researcher", output_key="notes", handler=_research_steps)
        writer = LlmAgent("writer", output_key="brief", handler=_writer_steps)
        root = LlmAgent("coordinator", sub_agents=[researcher, writer])

        session = Session("s-shared")
        final = root.run_shared_delegation(session, "SLA brief")

        types = [e.event_type for e in session.events]
        self.assertIn("tool_call", types)
        self.assertIn("tool_output", types)
        self.assertEqual(session.state["notes"], "Research findings: 99.95% SLA with EUR billing support.")
        self.assertEqual(session.state["brief"], final)
        self.assertEqual(session.state["brief"], "Executive Brief -> SLA brief")

    def test_scenario_separate_histories_via_agent_as_tool(self) -> None:
        orch_session = Session("s-orch")
        tool = AgentAsTool(LlmAgent("pricing-researcher", handler=_research_steps))

        output = tool.invoke(orch_session, "orchestrator", "Enterprise SLA")
        self.assertIn("99.95% SLA", output)

        # Internal tool_call('search_docs') exists ONLY in private_session, never caller session
        self.assertEqual(
            [e.event_type for e in tool.private_session.events],
            ["tool_input", "tool_call", "tool_output", "agent_response"],
        )
        self.assertEqual([e.event_type for e in orch_session.events], ["tool_call", "tool_output"])
        self.assertFalse(any("search_docs" in e.content for e in orch_session.events))

    def test_scenario_separate_histories_via_a2a_peer(self) -> None:
        peer = A2APeerEndpoint(LlmAgent("auditor", handler=_audit_steps))
        reply = peer.handle_message(A2AMessage(sender="orchestrator", task="verify", payload="INV-9"))

        self.assertEqual(reply.status, "completed")
        self.assertEqual(reply.final_output, "Verified compliance for INV-9")
        self.assertTrue(any("query_internal_ledger" in e.content for e in peer.private_session.events))
        self.assertEqual(len(peer.private_session.events), 4)

    def test_scenario_duplicate_output_key_rejected(self) -> None:
        s1 = LlmAgent("sub1", output_key="result")
        s2 = LlmAgent("sub2", output_key="result")
        with self.assertRaises(ValueError):
            LlmAgent("root", sub_agents=[s1, s2])

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["shared_session_event_count"], 7)
        self.assertEqual(summary["filtered_context_count"], 3)
        self.assertEqual(summary["orch_session_event_count"], 4)
        self.assertEqual(summary["tool_private_event_count"], 4)
        self.assertEqual(summary["a2a_private_event_count"], 4)


if __name__ == "__main__":
    unittest.main()
