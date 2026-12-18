"""Unit tests mapped 1-to-1 to specs/adaptive-rubrics.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adaptive_rubrics import (  # noqa: E402
    AdaptiveCriterion,
    AdaptiveEvaluationPipeline,
    AdaptiveRubricGenerator,
    FixedMetaRubric,
    GeneratedRubric,
    recommend_rubric_type,
)
from adaptive_rubrics_demo import run_demo  # noqa: E402


class AdaptiveRubricsTests(unittest.TestCase):
    """Offline verification of Adaptive Rubrics, Meta-Rubric audits, tool triage, and aggregation."""

    def test_scenario_heterogeneous_poetry_vs_code_rubrics(self) -> None:
        gen = AdaptiveRubricGenerator()
        poem = gen.generate_for_query(task_id="1", prompt="Write a haiku about autumn", domain="poetry")
        code = gen.generate_for_query(task_id="2", prompt="Debug Python async deadlock", domain="code_debug")

        poem_text = " ".join(c.operational_rule.lower() for c in poem.criteria)
        code_text = " ".join(c.operational_rule.lower() for c in code.criteria)
        self.assertIn("haiku", poem_text)
        self.assertIn("deadlock", code_text)
        self.assertNotEqual(poem.criteria, code.criteria)

    def test_scenario_fixed_meta_rubric_rejects_malformed_generated_rubrics(self) -> None:
        meta = FixedMetaRubric()
        pipeline = AdaptiveEvaluationPipeline(meta)

        malformed = GeneratedRubric(
            task_id="bad",
            domain="poetry",
            prompt="Write a haiku about autumn",
            criteria=(AdaptiveCriterion("Magic", "vibes match universe and good vibes"),),
        )
        audit = meta.audit(malformed)
        self.assertFalse(audit["passed"])
        self.assertIn("too_narrow_criteria_count", audit["failures"])
        self.assertIn("rubric_ignores_prompt_intent", audit["failures"])
        self.assertTrue(any(f.startswith("vague_or_nonsensical_criterion") for f in audit["failures"]))

        with self.assertRaises(ValueError):
            pipeline.evaluate_with_rubric(rubric=malformed, score=5.0)

        too_broad = GeneratedRubric(
            task_id="broad",
            domain="poetry",
            prompt="Write a haiku about autumn",
            criteria=tuple(
                AdaptiveCriterion(f"Haiku rule {i}", f"Check haiku syllable {i}")
                for i in range(6)
            ),
            scale_min=0,
            scale_max=10,
        )
        broad_audit = meta.audit(too_broad)
        self.assertFalse(broad_audit["passed"])
        self.assertIn("too_broad_criteria_count", broad_audit["failures"])
        self.assertIn("non_standard_scale", broad_audit["failures"])

    def test_scenario_prevent_misleading_cross_domain_aggregation(self) -> None:
        gen = AdaptiveRubricGenerator()
        pipeline = AdaptiveEvaluationPipeline()
        pipeline.evaluate_with_rubric(
            rubric=gen.generate_for_query(task_id="p1", prompt="Haiku rain", domain="poetry"),
            score=4.8,
        )
        pipeline.evaluate_with_rubric(
            rubric=gen.generate_for_query(task_id="l1", prompt="NDA brief", domain="legal_brief"),
            score=2.1,
        )

        strat = pipeline.aggregate_scores(stratify_by_domain=True)
        self.assertEqual(strat["warnings"], [])
        self.assertEqual(strat["by_domain"], {"poetry": 4.8, "legal_brief": 2.1})

        naive = pipeline.aggregate_scores(stratify_by_domain=False)
        self.assertEqual(len(naive["warnings"]), 1)
        self.assertIn("misleading_aggregation", naive["warnings"][0])

    def test_scenario_tool_malfunction_isolation_while_hill_climbing(self) -> None:
        gen = AdaptiveRubricGenerator()
        pipeline = AdaptiveEvaluationPipeline()
        r_ok = gen.generate_for_tool_call(task_id="1", tool_name="order_lookup", user_goal="Find order")
        r_bad = gen.generate_for_tool_call(task_id="2", tool_name="tax_calculator", user_goal="Compute EU tax")

        pipeline.evaluate_with_rubric(rubric=r_ok, score=4.9, component_name="order_lookup")
        pipeline.evaluate_with_rubric(rubric=r_bad, score=1.8, component_name="tax_calculator")

        report = pipeline.aggregate_scores(stratify_by_domain=True)
        self.assertEqual(report["weakest_tools"][0], ("tax_calculator", 1.8))

    def test_scenario_recommend_fixed_vs_adaptive_rubric_type(self) -> None:
        self.assertEqual(
            recommend_rubric_type(open_ended_variety=False, strict_longitudinal_tracking=True),
            "fixed",
        )
        self.assertEqual(
            recommend_rubric_type(open_ended_variety=True, strict_longitudinal_tracking=False),
            "adaptive_with_meta_rubric",
        )
        self.assertEqual(
            recommend_rubric_type(open_ended_variety=False, strict_longitudinal_tracking=True, internal_tool_triage=True),
            "adaptive_with_meta_rubric",
        )

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["fixed_rec"], "fixed")
        self.assertEqual(summary["adaptive_rec"], "adaptive_with_meta_rubric")
        self.assertTrue(summary["bad_rubric_rejected_by_meta"])
        self.assertEqual(summary["weakest_tool_identified"][0], "tax_calculator")
        self.assertTrue(summary["naive_blend_warnings"])


if __name__ == "__main__":
    unittest.main()
