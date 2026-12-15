"""Offline demo of consolidation problems, MERGE/OVERWRITE/REQUIRE_EXACT_MATCH, and allowed_topics."""

from __future__ import annotations

import datetime
import json

from memory_consolidation import ConsolidationEngine


def run_demo() -> dict[str, object]:
    """Demonstrate deduplication, conflict, evolution, decay, metadata strategies, and allowed_topics."""
    engine = ConsolidationEngine(default_ttl_seconds=3600.0)
    ts_str = datetime.datetime(2027, 1, 1, 12, 30, 0, tzinfo=datetime.timezone.utc).isoformat()

    # 1. Deduplication ("flight to NYC" + "trip to New York") + MERGE metadata
    tx1 = engine.generate(
        user_id="u1",
        utterance="I need a flight to NYC.",
        config={
            "metadata": {"source": {"string_value": "chat"}, "confidence": {"double_value": 0.9}},
            "metadata_merge_strategy": "MERGE",
        },
        now=1000.0,
    )
    tx2 = engine.generate(
        user_id="u1",
        utterance="I'm planning a trip to New York.",
        config={
            "metadata": {"updated_at": {"timestamp_value": ts_str}},
            "metadata_merge_strategy": "MERGE",
        },
        now=1010.0,
    )

    # 2. Evolution (general marketing -> leading Q4 marketing launch)
    engine.generate(user_id="u1", utterance="I'm interested in marketing.", now=1020.0)
    tx_evolve = engine.generate(
        user_id="u1", utterance="Actually leading the Q4 marketing launch project.", now=1030.0
    )

    # 3. Conflict resolution (seat preference) + REQUIRE_EXACT_MATCH isolation
    engine.generate(
        user_id="u1",
        utterance="I prefer window seat.",
        config={"metadata": {"channel": {"string_value": "web"}}, "metadata_merge_strategy": "MERGE"},
        now=1040.0,
    )
    tx_exact_miss = engine.generate(
        user_id="u1",
        utterance="Switch to aisle seat.",
        config={
            "metadata": {"channel": {"string_value": "mobile"}},
            "metadata_merge_strategy": "REQUIRE_EXACT_MATCH",
        },
        now=1050.0,
    )

    # 4. allowed_topics restriction ignoring NYC while allowing business_feedback
    tx_restricted = engine.generate(
        user_id="u1",
        utterance="Fly to NYC; feedback: Onboarding checklist is crystal clear",
        config={
            "allowed_topics": [
                {"managed_memory_topic": "USER_PERSONAL_INFO"},
                {"custom_memory_topic_label": "business_feedback"},
            ]
        },
        now=1060.0,
    )

    active_at_1100 = engine.retrieve_active(user_id="u1", now=1100.0)
    active_after_ttl = engine.retrieve_active(user_id="u1", now=6000.0)

    return {
        "nyc_dedup_ops": [tx1[0].operation, tx2[0].operation],
        "evolution_op": tx_evolve[0].operation,
        "exact_match_miss_op": tx_exact_miss[0].operation,
        "restricted_allowed_topics_keys": [t.semantic_key for t in tx_restricted],
        "active_count_before_ttl": len(active_at_1100),
        "active_count_after_ttl": len(active_after_ttl),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
