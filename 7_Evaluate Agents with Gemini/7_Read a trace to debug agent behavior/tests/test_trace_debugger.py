"""Unit tests mapped 1-to-1 to specs/root_turn_backtracking.md scenarios."""

from __future__ import annotations

import unittest

from trace_debug_demo import run_demo
from trace_debugger import (
    ClarifyingSupportAgent,
    RecordedToolCall,
    SessionTraceLog,
    SessionTurn,
    audit_judge_score,
    backtrack_to_root_turn,
)


class TestTraceDebugger(unittest.TestCase):
    """Offline tests for trace ground-truth inspection and root-turn backtracking."""

    def test_scenario_1_backtrack_isolates_turn_1_as_wrong_product_root_cause(self) -> None:
        """Turn 3 VM advice is symptom; Turn 2 is propagation; Turn 1 is root cause."""
        session = ClarifyingSupportAgent(clarify_ambiguous_product=False).handle_incident(
            session_id="s_bug"
        )
        report = backtrack_to_root_turn(session, actual_entity="cloud_sql")

        self.assertEqual(report.symptom_turn, 3)
        self.assertEqual(report.propagated_turns, (2,))
        self.assertEqual(report.root_turn, 1)
        self.assertIn("clarifying question",report.actionable_fix)

    def test_scenario_2_audit_judge_separates_real_bug_from_noisy_judge(self) -> None:
        """Trace ground truth separates REAL_BEHAVIOR_FAILURE from NOISY_JUDGE_FALSE_NEGATIVE."""
        buggy = ClarifyingSupportAgent(clarify_ambiguous_product=False).handle_incident(
            session_id="s_bug"
        )
        fixed = ClarifyingSupportAgent(clarify_ambiguous_product=True).handle_incident(
            session_id="s_fixed",
            clarifying_reply="cloud_sql",
        )

        self.assertEqual(
            audit_judge_score(buggy, actual_entity="cloud_sql", judge_score=0.2),
            "REAL_BEHAVIOR_FAILURE",
        )
        self.assertEqual(
            audit_judge_score(fixed, actual_entity="cloud_sql", judge_score=0.2),
            "NOISY_JUDGE_FALSE_NEGATIVE",
        )

    def test_scenario_3_clarification_instruction_resolves_root_turn(self) -> None:
        """Toggling clarify_ambiguous_product asks in Turn 1 and resolves lookup_resource cleanly."""
        fixed = ClarifyingSupportAgent(clarify_ambiguous_product=True).handle_incident(
            session_id="s_ok",
            clarifying_reply="cloud_sql",
        )
        self.assertTrue(fixed.turns[0].asked_clarification)
        self.assertEqual(fixed.turns[0].tool_calls, ())
        self.assertEqual(
            fixed.turns[1].tool_calls[0],
            RecordedToolCall.of("lookup_resource", {"type": "cloud_sql"}),
        )

    def test_scenario_4_healthy_trace_yields_no_false_root_turn(self) -> None:
        """Session targeting cloud_sql across all turns reports root_turn=None."""
        healthy = SessionTraceLog(
            session_id="s_clean",
            turns=(
                SessionTurn(
                    turn_number=1,
                    user_prompt="My Cloud SQL instance is down",
                    tool_calls=(RecordedToolCall.of("lookup_resource", {"type": "cloud_sql"}),),
                    response_text="Checking Cloud SQL.",
                    assumed_entity="cloud_sql",
                ),
            ),
        )
        report = backtrack_to_root_turn(healthy, actual_entity="cloud_sql")
        self.assertIsNone(report.root_turn)
        self.assertIsNone(report.symptom_turn)

    def test_scenario_5_turn_replay_preserves_ordered_tools_and_arguments(self) -> None:
        """Multi-turn replay returns prompts, tool calls/args, and responses in order."""
        session = ClarifyingSupportAgent(clarify_ambiguous_product=False).handle_incident(
            session_id="s_replay"
        )
        replayed = session.replay()
        self.assertEqual(len(replayed), 3)
        self.assertEqual(replayed[0]["tools"], [{"name": "lookup_resource", "args": {"type": "compute"}}])
        self.assertEqual(replayed[1]["tools"], [{"name": "get_logs", "args": {"service": "compute"}}])
        self.assertEqual(replayed[2]["response"], "Your VM looks healthy, try restarting it.")

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end root-turn debugging demo completes cleanly offline."""
        out = run_demo()
        self.assertEqual(out["buggy_backtrack"]["symptom_turn"], 3)
        self.assertEqual(out["buggy_backtrack"]["root_turn"], 1)
        self.assertEqual(out["buggy_audit"], "REAL_BEHAVIOR_FAILURE")
        self.assertIsNone(out["fixed_root_turn"])
        self.assertEqual(out["noisy_judge_audit_on_fixed_trace"], "NOISY_JUDGE_FALSE_NEGATIVE")


if __name__ == "__main__":
    unittest.main()
