"""Demonstrates 3-category context assembly, history compression, and cross-session memory."""

from __future__ import annotations

import json
from typing import Any

from context_engine import (
    ContextManager,
    ContextPayload,
    MemoryBank,
    SessionStore,
    SkillsRegistry,
)


def demo_llm(payload: ContextPayload) -> dict[str, Any]:
    """Echo back what the model actually received inside its engineered context window."""
    extracted = []
    if "prefer concise csv" in payload.immediate.user_prompt.lower():
        extracted.append("User prefers concise CSV tables for billing reports.")

    return {
        "answer": (
            f"Memories={len(payload.evidence.long_term_memories)}, "
            f"Skills={len(payload.evidence.loaded_skills)}, "
            f"Compressed={payload.was_compressed}"
        ),
        "extracted_memories": extracted,
    }


def run_context_demo() -> dict[str, Any]:
    sessions = SessionStore()
    memory_bank = MemoryBank()
    skills = SkillsRegistry()
    skills.register(
        "billing-dispute-playbook",
        keywords=("billing", "invoice", "dispute"),
        content="Verify invoice status before issuing credit memo.",
    )
    skills.register(
        "warehouse-safety",
        keywords=("forklift", "warehouse"),
        content="Unrelated warehouse safety protocol.",
    )

    # Seed 6 long turns in Session 1 to trigger anti-context-rot compression
    for i in range(6):
        sessions.append_turn("sess-1", "user", f"Turn {i} billing question with verbose details " * 4)
        sessions.append_turn("sess-1", "model", f"Turn {i} detailed billing explanation " * 4)

    mgr = ContextManager(
        system_instruction="You are an enterprise support assistant.",
        sessions=sessions,
        memory_bank=memory_bank,
        skills_registry=skills,
        rag_docs=[
            "Billing policy: refund disputes over $100 require manager approval.",
            "HR holiday calendar: office closed Jan 1.",
        ],
        history_budget_tokens=80,
    )

    turn_s1 = mgr.run_turn(
        user_id="priya",
        session_id="sess-1",
        user_prompt="I prefer concise CSV tables for billing dispute summaries.",
        llm_fn=demo_llm,
    )

    # Brand-new Session 2: empty session history, but MemoryBank recalls preference!
    turn_s2 = mgr.run_turn(
        user_id="priya",
        session_id="sess-2",
        user_prompt="Show billing dispute summary in tables.",
        llm_fn=demo_llm,
    )

    return {
        "session1_was_compressed": turn_s1["payload"].was_compressed,
        "session1_history_summary_present": bool(turn_s1["payload"].immediate.history_summary),
        "session1_loaded_skills": list(turn_s1["payload"].evidence.loaded_skills),
        "session2_recent_turns_count": len(turn_s2["payload"].immediate.recent_turns),
        "session2_recalled_memories": list(turn_s2["payload"].evidence.long_term_memories),
        "background_jobs_recorded": len(mgr.background_jobs),
    }


if __name__ == "__main__":
    print(json.dumps(run_context_demo(), indent=2))
