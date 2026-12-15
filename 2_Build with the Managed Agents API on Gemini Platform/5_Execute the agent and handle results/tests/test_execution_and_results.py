"""Unit tests mapped to specs/execute-and-results.md."""

from __future__ import annotations

import unittest

from cymbal_execution_demo import cymbal_step_producer
from execution_runtime import (
    DeclineReport,
    ExecutionDataPlane,
    RunStep,
    StepContentPart,
    consume_stream_with_poll_fallback,
    extract_final_answer,
)


class ExecutionAndResultsTests(unittest.TestCase):
    """Validates Lesson 5 background execution, reverse-scan, streaming, drop fallback, and schemas."""

    def setUp(self) -> None:
        self.plane = ExecutionDataPlane(step_producer=cymbal_step_producer)

    def test_scenario_sync_call_without_background_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.plane.create(agent="cymbal-merch-analyst", input="Hello", background=False)

    def test_scenario_reverse_scan_skips_trailing_empty_model_output(self) -> None:
        steps = [
            RunStep(type="model_output", content=(StepContentPart("Intermediate thought"),)),
            RunStep(type="function_call", tool_name="bash"),
            RunStep(type="model_output", content=(StepContentPart("Final verified verdict"),)),
            RunStep(type="model_output", content=()),
        ]
        self.assertEqual(extract_final_answer(steps), "Final verified verdict")

    def test_scenario_streaming_emits_lifecycle_and_thought_tokens_on_completed(self) -> None:
        result = consume_stream_with_poll_fallback(
            self.plane,
            agent="cymbal-merch-analyst",
            task="Analyze Q3 umbrella sales",
            response_format=DeclineReport,
        )
        self.assertFalse(result["fell_back_to_poll"])
        self.assertEqual(result["events_seen"][0], "created")
        self.assertEqual(result["events_seen"][-1], "completed")
        self.assertIn("start", result["events_seen"])
        self.assertIn("delta", result["events_seen"])
        self.assertIn("stop", result["events_seen"])
        self.assertIsNotNone(result["usage_from_stream"])
        self.assertEqual(result["usage_from_stream"].thought_tokens, 890)

    def test_scenario_dropped_stream_falls_back_to_polling_stored_run(self) -> None:
        result = consume_stream_with_poll_fallback(
            self.plane,
            agent="cymbal-merch-analyst",
            task="Analyze Q3 umbrella sales",
            response_format=DeclineReport,
            drop_after_events=4,
        )
        self.assertTrue(result["fell_back_to_poll"])
        self.assertEqual(result["status"], "completed")
        self.assertIsNone(result["usage_from_stream"])
        self.assertIsNone(result["usage_on_polled_run"])
        self.assertIsInstance(result["output"], DeclineReport)

    def test_scenario_response_format_validates_decline_report(self) -> None:
        result = consume_stream_with_poll_fallback(
            self.plane,
            agent="cymbal-merch-analyst",
            task="Analyze Q3 umbrella sales",
            response_format=DeclineReport,
        )
        report = result["output"]
        self.assertIsInstance(report, DeclineReport)
        self.assertEqual(report.classification, "STOCK_PROBLEM")
        self.assertEqual(len(report.worst_five), 5)
        self.assertEqual(report.worst_five[0].sku, "UMB-101")

    def test_unstored_run_cannot_be_polled_by_id(self) -> None:
        run = self.plane.create(
            agent="cymbal-merch-analyst",
            input="One-off",
            background=True,
            store=False,
        )
        with self.assertRaises(KeyError):
            self.plane.get(run.id)


if __name__ == "__main__":
    unittest.main()
