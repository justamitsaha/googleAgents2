"""Offline demo comparing ADK MemoryServices, Collaborative Stack, Memory+RAG, and Insights."""

from __future__ import annotations

import json

from memory_services import (
    ConversationSession,
    ExternalKnowledgeBase,
    InMemoryMemoryService,
    LangGraphAdapter,
    SessionTurn,
    VertexAiMemoryBankService,
    VertexAiRagMemoryService,
    build_agent_turn_context,
)


def run_demo() -> dict[str, object]:
    """Run comparison across all 3 MemoryServices plus Memory+RAG and trend aggregation."""
    app_name = "airline_assistant"
    verbose_session = ConversationSession(
        app_name=app_name,
        user_id="user-alice",
        session_id="sess-01",
        turns=[
            SessionTurn("user", "Hi there, thanks for helping me plan my upcoming trip with your booking desk."),
            SessionTurn("user", "I always prefer a window seat when flying.", tool_used="seat_picker", succeeded=True),
            SessionTurn("user", "Also my favorite team is Arsenal."),
            SessionTurn("user", "Can you explain your return policy for upgrades?"),
        ],
    )

    in_mem = InMemoryMemoryService()
    mem_bank = VertexAiMemoryBankService()
    rag_mem = VertexAiRagMemoryService(project_id="cymbal-prod", knowledge_corpus_id="conv-corpus-1")

    for svc in (in_mem, mem_bank, rag_mem):
        svc.add_session_to_memory(verbose_session)

    # Second user triggers recurring topic for privacy-preserving cross-user insights
    mem_bank.add_session_to_memory(
        ConversationSession(
            app_name=app_name,
            user_id="user-bob",
            session_id="sess-02",
            turns=[SessionTurn("user", "What is your return policy on seat upgrades?")],
        )
    )

    # Compare keyword InMemory vs semantic MemoryBank on query without literal "window"
    semantic_query = "Assign my airplane seating and baggage rules"
    in_mem_hits = [h.content for h in in_mem.search_memory(app_name, "user-alice", semantic_query)]
    bank_hits = [h.content for h in mem_bank.search_memory(app_name, "user-alice", semantic_query)]
    rag_hits = [h.content for h in rag_mem.search_memory(app_name, "user-alice", "window seat flying")]

    kb = ExternalKnowledgeBase(
        documents=[
            "Airline Baggage FAQ: Carry-on baggage limit is 10 kg plus 1 personal item.",
            "Seat Upgrade FAQ: Return policy allows upgrade credits up to 24h before departure.",
        ]
    )
    dual_ctx = build_agent_turn_context(
        app_name=app_name,
        user_id="user-alice",
        query=semantic_query,
        memory_service=mem_bank,
        knowledge_base=kb,
    )

    # Cross-framework sharing (LangGraph reads memories created by ADK session)
    langgraph_view = LangGraphAdapter(app_name, mem_bank).fetch_portable_memories("user-alice", "airplane seat")

    return {
        "in_memory_keyword_hits_on_semantic_query": in_mem_hits,
        "memory_bank_semantic_hits": bank_hits,
        "rag_memory_hits_count": len(rag_hits),
        "dual_ctx_rag_facts": dual_ctx["rag_facts"],
        "compaction_footprint": mem_bank.raw_vs_compacted_footprint(verbose_session),
        "langgraph_shared_count": len(langgraph_view),
        "anonymized_insights": mem_bank.aggregate_anonymized_insights(app_name),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
