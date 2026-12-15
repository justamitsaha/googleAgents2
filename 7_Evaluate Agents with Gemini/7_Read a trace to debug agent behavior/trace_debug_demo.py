"""Offline demo of backward root-turn debugging and judge-vs-trace auditing."""

from __future__ import annotations

import json

from trace_debugger import (
    ClarifyingSupportAgent,
    audit_judge_score,
    backtrack_to_root_turn,
)


def run_demo() -> dict[str, object]:
    """Run canonical Compute-vs-Cloud-SQL failure, backtrack to Turn 1, and apply fix."""
    buggy_agent = ClarifyingSupportAgent(clarify_ambiguous_product=False)
    buggy_session = buggy_agent.handle_incident(session_id="sess_bug_01")

    backtrack = backtrack_to_root_turn(buggy_session, actual_entity="cloud_sql")
    buggy_audit = audit_judge_score(buggy_session, actual_entity="cloud_sql", judge_score=0.20)

    # Apply root-turn fix: ask clarifying question first
    fixed_agent = ClarifyingSupportAgent(clarify_ambiguous_product=True)
    fixed_session = fixed_agent.handle_incident(
        session_id="sess_fixed_02",
        clarifying_reply="cloud_sql",
    )
    fixed_backtrack = backtrack_to_root_turn(fixed_session, actual_entity="cloud_sql")

    # Contrast when a noisy judge still underscores the fixed session
    noisy_judge_audit = audit_judge_score(
        fixed_session, actual_entity="cloud_sql", judge_score=0.20
    )

    return {
        "buggy_replay": buggy_session.replay(),
        "buggy_backtrack": {
            "symptom_turn": backtrack.symptom_turn,
            "propagated_turns": backtrack.propagated_turns,
            "root_turn": backtrack.root_turn,
            "actionable_fix": backtrack.actionable_fix,
        },
        "buggy_audit": buggy_audit,
        "fixed_root_turn": fixed_backtrack.root_turn,
        "noisy_judge_audit_on_fixed_trace": noisy_judge_audit,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
