"""Unit tests mapped 1-to-1 to specs/deterministic-metrics.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deterministic_metrics import (  # noqa: E402
    TelemetryAnalyzer,
    ToolInvocationTrace,
    TurnTelemetry,
    absolute_error,
    bleu1_precision,
    exact_match,
    execute_python_function_check,
    heuristic_language,
    regex_check,
    rouge1_f1,
    rouge1_recall,
    validate_json_schema,
)
from deterministic_metrics_demo import run_demo  # noqa: E402


class DeterministicMetricsTests(unittest.TestCase):
    """Offline tests covering telemetry, all 6 deterministic rules, and the similarity trap."""

    def test_scenario_telemetry_ttft_ttlt_costs_loops_and_pruning(self) -> None:
        bloat_tool = ToolInvocationTrace("slow_tool", 1500.0, 0.05, True, contributed_to_success=False)
        fast_tool = ToolInvocationTrace("fast_tool", 25.0, 0.001, True, contributed_to_success=True)

        turns = [
            TurnTelemetry(f"t{i}", 100.0, 250.0, 100, 30, "text", 0.001, tool_calls=(fast_tool,))
            for i in range(1, 9)
        ] + [
            TurnTelemetry("t9", 150.0, 2000.0, 200, 40, "image", 0.02, tool_calls=(bloat_tool,)),
            TurnTelemetry("t10", 160.0, 2200.0, 200, 50, "text", 0.002, tool_calls=(bloat_tool, fast_tool, fast_tool, fast_tool, fast_tool)),
        ]
        summary = TelemetryAnalyzer().aggregate(turns, tool_loop_threshold=5)
        self.assertEqual(summary["loop_detected_turns"], ["t10"])
        self.assertEqual(summary["prunable_tools"], ["slow_tool"])
        self.assertGreater(summary["external_tool_cost_usd"], 0.1)
        self.assertIn("image", summary["cost_by_modality_usd"])

    def test_scenario_all_six_deterministic_correctness_checks(self) -> None:
        self.assertEqual(exact_match("  Eligible_Return ", "eligible_return"), 1)
        self.assertEqual(exact_match("Eligible_Return", "eligible_return", normalize=False), 0)
        self.assertEqual(exact_match("denied", "eligible_return"), 0)

        abs_res = absolute_error(14.00, 14.50, max_error=0.50)
        self.assertEqual(abs_res["abs_error"], 0.50)
        self.assertTrue(abs_res["within_tolerance"])

        good_schema = validate_json_schema({"refund_amount": 14.5, "eligible": True}, {"refund_amount": float, "eligible": bool})
        bad_bool_as_float = validate_json_schema({"refund_amount": True, "eligible": True}, {"refund_amount": float, "eligible": bool})
        self.assertTrue(good_schema["valid"])
        self.assertFalse(bad_bool_as_float["valid"])

        self.assertTrue(
            regex_check("mail: ops@cymbal.com", must_match=r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", must_not_match=r"\b\d{4}-\d{4}-\d{4}-\d{4}\b")["passed"]
        )
        self.assertFalse(regex_check("card 4111-1111-1111-1111", must_not_match=r"\b\d{4}-\d{4}-\d{4}-\d{4}\b")["passed"])

        self.assertEqual(heuristic_language("Hola, su reembolso fue aprobado."), "es")
        self.assertEqual(heuristic_language("Hello, your refund is approved."), "en")

        exec_res = execute_python_function_check(
            "def add_tax(x):\n    return round(x * 1.1, 2)\n",
            fn_name="add_tax",
            test_cases=[((10.0,), 11.0)],
        )
        self.assertTrue(exec_res["passed"])

    def test_scenario_single_ground_truth_trap_penalizes_paraphrase(self) -> None:
        ref = "Customer requested a refund for a damaged shirt. Refund approved."
        output_a = "A shirt was damaged, so the user asked for a refund, which we granted."
        output_b = "Refund approved shirt damaged customer shirt refund shirt."

        self.assertGreater(bleu1_precision(output_b, ref), bleu1_precision(output_a, ref))
        self.assertGreater(rouge1_f1(output_b, ref), rouge1_f1(output_a, ref))

    def test_scenario_combined_sla_and_schema_gate(self) -> None:
        turns = [TurnTelemetry("slow", 300.0, 2500.0, 500, 100, "text", 0.005)]
        tel = TelemetryAnalyzer().aggregate(turns)
        schema = validate_json_schema({"refund_amount": 10.0}, {"refund_amount": float, "eligible": bool})

        sla_ok = tel["p90_ttlt_ms"] <= 500.0 and schema["valid"]
        self.assertFalse(sla_ok)

    def test_scenario_repeatability_and_determinism(self) -> None:
        turns = [TurnTelemetry("t1", 90.0, 210.0, 80, 20, "text", 0.001)]
        r1 = TelemetryAnalyzer().aggregate(turns)
        r2 = TelemetryAnalyzer().aggregate(turns)
        self.assertEqual(r1, r2)
        self.assertEqual(exact_match("Approve", "approve"), exact_match("Approve", "approve"))
        self.assertEqual(rouge1_recall("refund approved", "refund approved"), 1.0)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["loop_turns"], ["t-10"])
        self.assertEqual(summary["prunable_slow_tools"], ["legacy_crm_enricher"])
        self.assertTrue(all(summary["deterministic"].values()))
        self.assertTrue(summary["single_ground_truth_trap"]["gibberish_beat_paraphrase_bleu1"])
        self.assertTrue(summary["single_ground_truth_trap"]["gibberish_beat_paraphrase_f1"])


if __name__ == "__main__":
    unittest.main()
