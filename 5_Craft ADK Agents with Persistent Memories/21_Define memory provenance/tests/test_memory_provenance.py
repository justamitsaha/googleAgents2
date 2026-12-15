"""Unit tests mapped 1-to-1 to specs/memory-provenance.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_provenance import ProvenanceMemoryBank  # noqa: E402
from provenance_demo import run_demo  # noqa: E402


class MemoryProvenanceTests(unittest.TestCase):
    """Offline verification of Memory/MemoryRevision lineage, trust hierarchy, revocation, and decay."""

    def test_scenario_three_source_modes_and_child_revisions(self) -> None:
        bank = ProvenanceMemoryBank()
        sess = bank.register_session(
            "sess-abc",
            user_id="u-123",
            events=[{"content": {"role": "user", "parts": [{"text": "I work with LLM agents!"}]}}],
        )
        m1 = bank.generate(
            vertex_session_source={"session": sess.resource_name},
            source_id="vs-1",
            semantic_key="work_bio",
            now=100.0,
        )
        self.assertEqual(m1.scope, {"user_id": "u-123"})
        self.assertEqual(len(m1.revisions), 1)
        self.assertEqual(m1.revisions[0].extracted_memories[0].fact, "note")

        m2 = bank.generate(
            direct_contents_source={
                "events": [{"content": {"role": "user", "parts": [{"text": "role=Staff Engineer"}]}}]
            },
            scope={"user_id": "u-123"},
            source_id="dc-1",
            semantic_key="work_bio",
            now=110.0,
        )
        m3 = bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "lang=Python"}]},
            scope={"user_id": "u-123"},
            source_id="dm-1",
            semantic_key="work_bio",
            now=120.0,
        )
        self.assertIs(m1, m2)
        self.assertIs(m2, m3)
        self.assertEqual(len(m3.revisions), 3)
        self.assertIn("/revisions/rev-3", m3.revisions[-1].name)

    def test_scenario_trust_hierarchy_overrides_low_trust_and_blocks_tool_output(self) -> None:
        bank = ProvenanceMemoryBank()
        scope = {"user_id": "u-1"}

        with self.assertRaises(ValueError):
            bank.generate(
                direct_memories_source={"direct_memories": [{"fact": "api_latency=400ms"}]},
                scope=scope,
                source_tier="tool_output",
            )

        bank.generate(
            direct_contents_source={"events": [{"content": {"role": "user", "parts": [{"text": "city=Chicago"}]}}]},
            scope=scope,
            source_tier="user_implicit",
            semantic_key="home",
            now=100.0,
        )
        # Newer implicit? Wait — CRM bootstrapped overrides implicit even if implicit arrived right next unless explicitly higher
        mem = bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "city=Austin"}]},
            scope=scope,
            source_tier="bootstrapped",
            semantic_key="home",
            now=105.0,
        )
        # Subsequent weak implicit assertion shouldn't downgrade trusted CRM data
        mem_after = bank.generate(
            direct_contents_source={"events": [{"content": {"role": "user", "parts": [{"text": "city=Maybe Chicago"}]}}]},
            scope=scope,
            source_tier="user_implicit",
            semantic_key="home",
            now=110.0,
        )
        self.assertEqual(mem.fact, "city=Austin")
        self.assertEqual(mem_after.fact, "city=Austin")

    def test_scenario_selective_source_revocation_regenerates_surviving_sources(self) -> None:
        bank = ProvenanceMemoryBank()
        scope = {"user_id": "u-1"}
        bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "tier=Enterprise"}]},
            scope=scope,
            source_id="src-crm",
            source_tier="bootstrapped",
            semantic_key="prefs",
            now=100.0,
        )
        mem = bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "seat=window; meal=vegetarian"}]},
            scope=scope,
            source_id="src-chat-1",
            source_tier="user_explicit",
            semantic_key="prefs",
            now=110.0,
        )
        self.assertIn("tier=Enterprise", mem.fact)

        res = bank.revoke_source("src-crm", now=120.0)
        self.assertEqual(res["deleted"], [])
        self.assertEqual(res["regenerated"], [mem.name])
        self.assertNotIn("tier=Enterprise", mem.fact)
        self.assertIn("seat=window", mem.fact)
        self.assertIn("meal=vegetarian", mem.fact)

    def test_scenario_corroboration_boost_and_time_decay_system_prompt(self) -> None:
        bank = ProvenanceMemoryBank(revisions_per_candidate_count=10)
        scope = {"user_id": "u-1"}

        # Outlier implicit memory from a single source
        outlier = bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "hobby=chess"}]},
            scope=scope,
            source_id="chat-1",
            source_tier="user_implicit",
            semantic_key="hobby",
            now=1000.0,
        )
        # Corroborated memory across 3 distinct trusted sources
        for idx, tier in enumerate(("bootstrapped", "user_explicit", "user_explicit"), start=1):
            corroborated = bank.generate(
                direct_memories_source={"direct_memories": [{"fact": "lang=Python"}]},
                scope=scope,
                source_id=f"trusted-{idx}",
                source_tier=tier,
                semantic_key="language",
                now=1000.0,
            )

        c_out = bank.score_confidence(outlier, now=1000.0)
        c_corr = bank.score_confidence(corroborated, now=1000.0)
        self.assertGreater(c_corr, c_out)

        decayed = bank.score_confidence(corroborated, now=1000.0 + 86400.0)
        self.assertLess(decayed, c_corr)

        prompt_ctx = bank.build_system_prompt_context(scope=scope, now=1000.0)
        self.assertIn("[confidence=", prompt_ctx["system_prompt_block"])
        self.assertIn("lang=Python", prompt_ctx["system_prompt_block"])

    def test_scenario_active_pruning_removes_decayed_low_confidence_only(self) -> None:
        bank = ProvenanceMemoryBank()
        scope = {"user_id": "u-1"}
        stale = bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "mood=tired"}]},
            scope=scope,
            source_id="old-chat",
            source_tier="user_implicit",
            semantic_key="stale_mood",
            now=100.0,
        )
        fresh = bank.generate(
            direct_memories_source={"direct_memories": [{"fact": "stack=ADK"}]},
            scope=scope,
            source_id="fresh-crm",
            source_tier="bootstrapped",
            semantic_key="stack",
            now=90000.0,
        )
        pruned = bank.prune_low_confidence(min_confidence=0.45, now=90100.0)
        self.assertEqual(pruned, [stale.name])
        ctx = bank.build_system_prompt_context(scope=scope, now=90100.0)
        self.assertEqual(len(ctx["injected_records"]), 1)
        self.assertEqual(ctx["injected_records"][0]["memory"], fresh.name)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertTrue(summary["tool_output_discouraged_blocked"])
        self.assertIn("city=Austin", summary["fact_before_revoke"])
        self.assertIn("seat=window", summary["fact_after_revoke"])
        self.assertNotIn("tier=Enterprise", summary["fact_after_revoke"])
        self.assertEqual(summary["pruned_after_48h"], 1)


if __name__ == "__main__":
    unittest.main()
