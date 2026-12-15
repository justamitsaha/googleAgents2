"""Unit tests mapped 1-to-1 to specs/memory-consolidation.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from consolidation_demo import run_demo  # noqa: E402
from memory_consolidation import ConsolidationEngine  # noqa: E402


class MemoryConsolidationTests(unittest.TestCase):
    """Offline tests covering deduplication, evolution, metadata strategies, allowed_topics, TTL."""

    def test_scenario_dedup_paraphrased_facts(self) -> None:
        engine = ConsolidationEngine()
        t1 = engine.generate(user_id="u1", utterance="I need a flight to NYC", now=100.0)
        t2 = engine.generate(user_id="u1", utterance="I'm planning a trip to New York", now=110.0)

        self.assertEqual(t1[0].operation, "ADD")
        self.assertEqual(t2[0].operation, "UPDATE")
        active = engine.retrieve_active(user_id="u1", now=120.0)
        self.assertEqual(len(active), 1)
        self.assertIn("New York City", active[0].content)

    def test_scenario_conflict_resolution_and_information_evolution(self) -> None:
        engine = ConsolidationEngine()
        engine.generate(user_id="u1", utterance="Interested in marketing", now=100.0)
        tx = engine.generate(user_id="u1", utterance="Actually leading the Q4 marketing launch project", now=110.0)
        self.assertEqual(tx[0].operation, "UPDATE")
        self.assertEqual(tx[0].reason, "evolution")
        self.assertIn("Q4", tx[0].new_content or "")

        engine.generate(user_id="u1", utterance="Prefer window seat", now=120.0)
        seat_upd = engine.generate(user_id="u1", utterance="Prefer aisle seat", now=130.0)
        self.assertEqual(seat_upd[0].operation, "UPDATE")
        seat_records = [r for r in engine.retrieve_active(user_id="u1", now=135.0) if r.semantic_key == "pref:seat"]
        self.assertEqual(len(seat_records), 1)
        self.assertIn("aisle", seat_records[0].content)

    def test_scenario_metadata_merge_overwrite_and_exact_match(self) -> None:
        engine = ConsolidationEngine()
        engine.generate(
            user_id="u1",
            utterance="Prefer window seat",
            config={
                "metadata": {"env": {"string_value": "prod"}, "owner": {"string_value": "sales"}},
                "metadata_merge_strategy": "MERGE",
            },
            now=100.0,
        )
        # MERGE keeps existing + adds new
        engine.generate(
            user_id="u1",
            utterance="Prefer aisle seat",
            config={"metadata": {"reviewed": {"bool_value": True}}, "metadata_merge_strategy": "MERGE"},
            now=110.0,
        )
        rec = engine.retrieve_active(user_id="u1", now=115.0)[0]
        self.assertEqual(set(rec.metadata.keys()), {"env", "owner", "reviewed"})

        # OVERWRITE replaces entire metadata dict
        engine.generate(
            user_id="u1",
            utterance="Prefer window seat",
            config={"metadata": {"tier": {"string_value": "gold"}}, "metadata_merge_strategy": "OVERWRITE"},
            now=120.0,
        )
        rec_ow = engine.retrieve_active(user_id="u1", now=125.0)[0]
        self.assertEqual(rec_ow.metadata, {"tier": {"string_value": "gold"}})

        # REQUIRE_EXACT_MATCH refuses mismatched candidate -> creates separate entry
        tx_exact = engine.generate(
            user_id="u1",
            utterance="Prefer aisle seat",
            config={
                "metadata": {"tier": {"string_value": "silver"}},
                "metadata_merge_strategy": "REQUIRE_EXACT_MATCH",
            },
            now=130.0,
        )
        self.assertEqual(tx_exact[0].operation, "ADD")
        self.assertEqual(len(engine.retrieve_active(user_id="u1", now=135.0)), 2)

    def test_scenario_allowed_topics_restricts_extraction(self) -> None:
        engine = ConsolidationEngine()
        txs = engine.generate(
            user_id="u1",
            utterance="My name is Maya. Fly to NYC. feedback: Fast onboarding",
            config={
                "allowed_topics": [
                    {"managed_memory_topic": "USER_PERSONAL_INFO"},
                    {"custom_memory_topic_label": "business_feedback"},
                ]
            },
            now=100.0,
        )
        keys = {t.semantic_key for t in txs}
        self.assertEqual(keys, {"user:name", "custom:business_feedback"})
        self.assertNotIn("travel:nyc", keys)

    def test_scenario_ttl_relevance_decay_pruning(self) -> None:
        engine = ConsolidationEngine(default_ttl_seconds=500.0)
        engine.generate(user_id="u1", utterance="Prefer window seat", now=100.0)
        self.assertEqual(len(engine.retrieve_active(user_id="u1", now=550.0)), 1)
        self.assertEqual(engine.retrieve_active(user_id="u1", now=700.0), [])
        self.assertEqual(engine.transaction_log[-1].operation, "PRUNE_TTL")

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["nyc_dedup_ops"], ["ADD", "UPDATE"])
        self.assertEqual(summary["evolution_op"], "UPDATE")
        self.assertEqual(summary["exact_match_miss_op"], "ADD")
        self.assertEqual(summary["restricted_allowed_topics_keys"], ["custom:business_feedback"])
        self.assertEqual(summary["active_count_after_ttl"], 0)


if __name__ == "__main__":
    unittest.main()
