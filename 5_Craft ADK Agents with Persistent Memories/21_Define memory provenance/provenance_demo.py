"""Offline demo of Memory/MemoryRevision provenance, trust conflicts, revocation, and confidence."""

from __future__ import annotations

import json

from memory_provenance import ProvenanceMemoryBank


def run_demo() -> dict[str, object]:
    """Run all three generate inputs, trust conflict resolution, selective revocation, and decay."""
    bank = ProvenanceMemoryBank(revisions_per_candidate_count=10)
    scope = {"user_id": "123"}

    # 1. Tool output memory generation is discouraged and blocked by default
    try:
        bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "weather=rain"}]},
            scope=scope,
            source_tier="tool_output",
        )
        tool_blocked = False
    except ValueError:
        tool_blocked = True

    # 2. Implicit chat claim vs Bootstrapped CRM high-trust truth on Vertex Session + Direct
    sess = bank.register_session(
        "sess-100",
        user_id="123",
        events=[{"content": {"role": "user", "parts": [{"text": "city=Chicago"}]}}],
    )
    bank.generate(
        vertex_session_source={"session": sess.resource_name},
        source_id="chat-sess-100",
        source_tier="user_implicit",
        semantic_key="customer_profile",
        now=1000.0,
    )
    bank.generate(
        direct_memories_source={"direct_memories": [{"fact": "city=Austin; tier=Enterprise"}]},
        scope=scope,
        source_id="crm-sync-01",
        source_tier="bootstrapped",
        semantic_key="customer_profile",
        now=1010.0,
    )
    mem_before_revoke = bank.generate(
        direct_contents_source={"events": [{"content": {"role": "user", "parts": [{"text": "seat=window"}]}}]},
        scope=scope,
        source_id="explicit-form-02",
        source_tier="user_explicit",
        semantic_key="customer_profile",
        now=1020.0,
    )
    fact_before_revoke = mem_before_revoke.fact
    rev_count_before = len(mem_before_revoke.revisions)

    # 3. Revoke ONLY "crm-sync-01" -> regenerates surviving chat + form facts without blanket delete
    revoke_summary = bank.revoke_source("crm-sync-01", now=1030.0)
    fact_after_revoke = mem_before_revoke.fact

    # 4. System prompt injection with dynamic confidence before and after decay
    fresh_ctx = bank.build_system_prompt_context(scope=scope, now=1040.0)
    pruned_stale = bank.prune_low_confidence(min_confidence=0.45, now=1040.0 + (2 * 86400.0))

    return {
        "tool_output_discouraged_blocked": tool_blocked,
        "fact_before_revoke": fact_before_revoke,
        "revision_count_before_revoke": rev_count_before,
        "revoke_summary": revoke_summary,
        "fact_after_revoke": fact_after_revoke,
        "fresh_system_prompt_block": fresh_ctx["system_prompt_block"],
        "pruned_after_48h": len(pruned_stale),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
