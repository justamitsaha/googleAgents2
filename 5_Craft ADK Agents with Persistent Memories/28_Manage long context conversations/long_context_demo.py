"""Offline demo comparing ContextFilterPlugin, Token Truncation, and Recursive Compaction."""

from __future__ import annotations

import json

from long_context_manager import (
    App,
    ContextFilterPlugin,
    EventsCompactionConfig,
    PersistedSession,
    TokenBudgetTruncator,
)


def run_demo() -> dict[str, object]:
    """Simulate a 12-turn session exercising plugins, truncation, recursive compaction, and triggers."""
    # 1. ContextFilterPlugin (non-destructive sliding window of last 4 turns)
    filter_app = App(name="filtered_app", plugins=[ContextFilterPlugin(num_invocations_to_keep=4)])
    s_filter = PersistedSession("s-filter")
    for idx in range(1, 11):
        filter_app.append_turn(
            s_filter,
            user_text=f"Question number {idx}",
            agent_text=f"Answer number {idx}",
            timestamp=100.0 + idx,
        )
    filtered_ctx = filter_app.build_model_context(s_filter, latest_user_query="Current question 11")

    # 2. TokenBudgetTruncator backward limit
    truncator = TokenBudgetTruncator(max_tokens=45)
    truncated_ctx = App(name="trunc_app").build_model_context(s_filter, token_truncator=truncator)

    # 3. Recursive summarization (compaction_interval=5, overlap_size=1) across 11 turns + idle trigger
    compact_app = App(
        name="compact_app",
        events_compaction_config=EventsCompactionConfig(
            compaction_interval=5,
            overlap_size=1,
            idle_timeout_seconds=900.0,
        ),
    )
    s_compact = PersistedSession("s-compact")
    triggers: list[str] = []
    for idx in range(1, 11):
        trig = compact_app.append_turn(
            s_compact,
            user_text=f"Step {idx} request about production scaling limits",
            agent_text=f"Step {idx} guidance recorded cleanly",
            timestamp=1000.0 + idx * 10,
        )
        if trig:
            triggers.append(trig)
            compact_app.flush_background_compaction()

    # Turn 11 + Turn 12 followed by 20-minute inactivity time trigger
    compact_app.append_turn(s_compact, user_text="Idle gap item 11", agent_text="Noted 11", timestamp=1200.0)
    compact_app.append_turn(s_compact, user_text="Idle gap item 12", agent_text="Noted 12", timestamp=1210.0)
    idle_trig = compact_app.check_idle_trigger(s_compact, now=1210.0 + 1200.0)
    if idle_trig:
        triggers.append(idle_trig)
        compact_app.flush_background_compaction()

    compact_ctx = compact_app.build_model_context(s_compact, latest_user_query="Final status check")

    return {
        "filter_stored_events": filtered_ctx["stored_events_total"],
        "filter_tail_sent": filtered_ctx["tail_events_sent"],
        "token_truncated_tokens": truncated_ctx["sent_tokens"],
        "compaction_triggers_fired": triggers,
        "compaction_watermark_idx": compact_ctx["covered_watermark_idx"],
        "compaction_tail_kept_overlap": compact_ctx["tail_events_sent"],
        "compaction_raw_vs_sent_tokens": {
            "raw": compact_ctx["raw_tokens"],
            "sent": compact_ctx["sent_tokens"],
        },
        "recursive_summarizer_calls": s_compact.compacted_summary.summarizer_calls,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
