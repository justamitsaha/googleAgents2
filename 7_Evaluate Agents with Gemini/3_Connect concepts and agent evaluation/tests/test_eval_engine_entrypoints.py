"""Unit tests mapped 1-to-1 to specs/eval_modes_and_entry_points.md scenarios."""

from __future__ import annotations

import unittest

from eval_engine_entrypoints import (
    COURSE_STAGE_MAP,
    ConsoleWizardEntryPoint,
    GeminiSDKEntryPoint,
    OnlineMonitorScheduler,
    SessionSample,
    UnifiedGeminiEvalEngine,
    recommend_evaluation_plan,
)
from eval_modes_demo import run_demo


class TestEvalEngineEntryPoints(unittest.TestCase):
    """Offline tests verifying shared eval engine parity and lifecycle separation."""

    def test_scenario_1_console_wizard_and_sdk_parity(self) -> None:
        """Both Console Wizard and Gemini SDK hit the same engine with identical scores."""
        engine = UnifiedGeminiEvalEngine()
        wizard = ConsoleWizardEntryPoint(engine)
        sdk = GeminiSDKEntryPoint(engine)

        dataset = [
            SessionSample("s1", "captured", True, True),
            SessionSample("s2", "simulated", False, True),
        ]
        wiz_out = wizard.run_new_experiment_wizard(dataset)
        sdk_out = sdk.run_offline_experiment(dataset)

        self.assertEqual(wiz_out.pass_rate, sdk_out.pass_rate)
        self.assertEqual(wiz_out.per_session_passed, sdk_out.per_session_passed)
        self.assertEqual(wiz_out.entry_point, "console_wizard")
        self.assertEqual(sdk_out.entry_point, "gemini_sdk")

    def test_scenario_2_offline_ad_hoc_and_cicd_regression_gating(self) -> None:
        """Offline experiments support ad-hoc dev runs and fail CI/CD gates on regressions."""
        engine = UnifiedGeminiEvalEngine()
        sdk = GeminiSDKEntryPoint(engine, min_ci_pass_rate=0.90)
        samples = [
            SessionSample("s1", "captured", True, True),
            SessionSample("s2", "captured", False, True),
        ]

        result, ci_passed = sdk.run_ci_regression_gate(samples)
        self.assertEqual(result.mode, "offline")
        self.assertEqual(result.cadence, "ci_cd")
        self.assertEqual(result.pass_rate, 0.5)
        self.assertFalse(ci_passed)

    def test_scenario_3_online_monitor_samples_live_traffic_on_schedule(self) -> None:
        """OnlineMonitor scores live traffic samples and alerts when quality drifts."""
        engine = UnifiedGeminiEvalEngine()
        monitor = OnlineMonitorScheduler(engine, min_pass_rate=0.80)

        t1 = monitor.run_scheduled_tick(
            tick_label="t1",
            sampler=lambda: [SessionSample("l1", "live_traffic", True, True)],
        )
        t2 = monitor.run_scheduled_tick(
            tick_label="t2",
            sampler=lambda: [
                SessionSample("l2", "live_traffic", True, True),
                SessionSample("l3", "live_traffic", False, True),
            ],
        )

        self.assertFalse(t1["drift_alert"])
        self.assertTrue(t2["drift_alert"])
        self.assertEqual(len(monitor.history), 2)

        with self.assertRaises(ValueError):
            monitor.run_scheduled_tick(
                tick_label="bad_source",
                sampler=lambda: [SessionSample("s1", "captured", True, True)],
            )

    def test_scenario_4_lifecycle_stage_router(self) -> None:
        """Each lifecycle stage maps cleanly to its mode, cadence, entry point, and tab."""
        dev_plan = recommend_evaluation_plan("dev_build")
        ci_plan = recommend_evaluation_plan("ci_cd_release")
        prod_plan = recommend_evaluation_plan("production_live")

        self.assertEqual((dev_plan.mode, dev_plan.cadence, dev_plan.entry_point), ("offline", "ad_hoc", "Console Wizard"))
        self.assertEqual((ci_plan.mode, ci_plan.cadence, ci_plan.entry_point), ("offline", "ci_cd", "Gemini Platform SDK"))
        self.assertEqual((prod_plan.mode, prod_plan.cadence), ("online", "scheduled"))

    def test_scenario_5_course_stage_map_distinct_responsibilities(self) -> None:
        """Course stages progress distinctly from orientation through optimization."""
        stages = [item["stage"] for item in COURSE_STAGE_MAP]
        surfaces = [item["surface"] for item in COURSE_STAGE_MAP]
        self.assertEqual(len(stages), 5)
        self.assertEqual(len(set(surfaces)), 5)

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end demo script runs cleanly offline."""
        out = run_demo()
        self.assertTrue(out["parity_exact_match"])
        self.assertFalse(out["ci_gate"]["ci_passed"])
        self.assertEqual(out["course_stages"], 5)


if __name__ == "__main__":
    unittest.main()
