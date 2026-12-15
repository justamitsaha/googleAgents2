"""Unit tests mapped 1-to-1 to specs/custom_metrics_registry.md scenarios."""

from __future__ import annotations

import unittest

from custom_metrics_authoring import (
    CustomCodeMetric,
    CustomLLMMetric,
    ReusableMetricRegistry,
    TraceSample,
    recommend_custom_metric_kind,
)
from custom_metrics_demo import run_demo


class TestCustomMetricsAuthoring(unittest.TestCase):
    """Offline tests covering Custom LLM/Code metrics, registry reuse, and duplication."""

    def test_scenario_1_recommend_code_for_objective_and_llm_for_judgment(self) -> None:
        """Code checks handle verifiable outputs; LLM judges handle subjective tone."""
        self.assertEqual(recommend_custom_metric_kind(verifiable_in_code=True), "custom_code")
        self.assertEqual(recommend_custom_metric_kind(verifiable_in_code=False), "custom_llm")

    def test_scenario_2_sample_template_builds_editable_rubric_with_ladder(self) -> None:
        """Sample helper produces named criterion, editable instruction, and score ladder."""
        metric = CustomLLMMetric.from_sample_template(
            name="calm_tone",
            criterion="Clarity",
            instruction="Check empathetic yet concise tone.",
        )
        self.assertEqual(metric.criteria, ("Clarity",))
        self.assertEqual(metric.instruction, "Check empathetic yet concise tone.")
        self.assertIn(5, metric.rating_ladder)
        scored = metric.score(
            TraceSample("s1", "Urgent!", "I understand and escalated cleanly.", {})
        )
        self.assertEqual(scored["rating"], 5)
        self.assertEqual(scored["normalized_score"], 1.0)

    def test_scenario_3_mix_and_reuse_custom_metrics_across_eval_and_monitor(self) -> None:
        """Registry executes mixed CustomCode + CustomLLM metrics identically in offline & online."""
        reg = ReusableMetricRegistry()
        reg.register(CustomLLMMetric.from_sample_template(name="tone", criterion="Calm Tone"))
        reg.register(
            CustomCodeMetric(
                name="valid_schema",
                description="Must include ticket_id",
                check_fn=lambda s: "ticket_id" in s.tool_output,
            )
        )
        sample = TraceSample("s2", "Broken!", "I understand, escalating.", {"ticket_id": "T1"})

        offline = reg.evaluate("exp_offline", ["tone", "valid_schema"], sample)
        online = reg.evaluate("mon_online", ["tone", "valid_schema"], sample)
        self.assertEqual(offline["scores"], online["scores"])
        self.assertEqual(offline["scores"]["valid_schema"]["normalized_score"], 1.0)

    def test_scenario_4_in_use_metric_requires_duplicate_instead_of_in_place_edit(self) -> None:
        """In-place mutation raises RuntimeError once a metric has active dependents."""
        reg = ReusableMetricRegistry()
        reg.register(CustomLLMMetric.from_sample_template(name="tone", criterion="Clarity"))
        reg.attach_target("tone", "prod_monitor_1")

        with self.assertRaises(RuntimeError):
            reg.update_in_place("tone", criteria=("Brevis",))

        variant = reg.duplicate_metric("tone", "tone_v2", criteria=("Clarity", "Conciseness"))
        self.assertEqual(variant.name, "tone_v2")
        self.assertEqual(variant.criteria, ("Clarity", "Conciseness"))  # type: ignore[union-attr]

    def test_scenario_5_custom_code_metric_deterministically_checks_payload_keys(self) -> None:
        """CustomCodeMetric returns 0.0 when keys are missing and 1.0 when present."""
        code_metric = CustomCodeMetric(
            name="ticket_payload",
            description="Requires ticket_id and status.",
            check_fn=lambda s: {"ticket_id", "status"}.issubset(s.tool_output.keys()),
        )
        bad = TraceSample("bad", "Check", "Done", {"ticket_id": "123"})
        good = TraceSample("good", "Check", "Done", {"ticket_id": "123", "status": "open"})

        self.assertEqual(code_metric.score(bad)["normalized_score"], 0.0)
        self.assertEqual(code_metric.score(good)["normalized_score"], 1.0)

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end custom metric authoring demo runs cleanly offline."""
        out = run_demo()
        self.assertTrue(out["online_monitor_parity"])
        self.assertTrue(out["in_place_mutation_blocked"])
        self.assertEqual(out["recommended_kinds"], {"tone": "custom_llm", "tool_schema": "custom_code"})


if __name__ == "__main__":
    unittest.main()
