"""Unit tests mapped 1-to-1 to specs/offline_eval_launcher.md scenarios."""

from __future__ import annotations

import unittest

from offline_eval_demo import run_demo
from offline_eval_launcher import (
    DEFAULT_CORE_METRICS,
    BulkExperimentConfig,
    CapturedSession,
    CapturedTrace,
    OfflineEvaluationRunner,
    OfflineTelemetryStore,
)


class TestOfflineEvalLauncher(unittest.TestCase):
    """Offline tests for bulk New Experiment runs and Traces > Session ad-hoc evals."""

    def _build_store(self) -> OfflineTelemetryStore:
        store = OfflineTelemetryStore()
        store.add_session(
            CapturedSession(
                session_id="s_v1_h10",
                version_id="v1",
                hour_utc=10,
                traces=(CapturedTrace("t_a", "s_v1_h10", "v1", 10),),
                goal_reached=True,
            )
        )
        store.add_session(
            CapturedSession(
                session_id="s_v1_h12",
                version_id="v1",
                hour_utc=12,
                traces=(
                    CapturedTrace("t_b1", "s_v1_h12", "v1", 12),
                    CapturedTrace("t_b2", "s_v1_h12", "v1", 12),
                ),
                goal_reached=False,
            )
        )
        store.add_session(
            CapturedSession(
                session_id="s_v1_h16",
                version_id="v1",
                hour_utc=16,
                traces=(CapturedTrace("t_c", "s_v1_h16", "v1", 16),),
                goal_reached=True,
            )
        )
        store.add_session(
            CapturedSession(
                session_id="s_v2_h11",
                version_id="v2",
                hour_utc=11,
                traces=(CapturedTrace("t_d", "s_v2_h11", "v2", 11),),
                goal_reached=True,
            )
        )
        return store

    def test_scenario_1_bulk_filters_sessions_by_version_and_time_window(self) -> None:
        """Filtering by version=v1 and hour_range=(10, 14) excludes other versions/hours."""
        store = self._build_store()
        filtered = store.filter_sessions(version_id="v1", hour_range=(10, 14))
        self.assertEqual([s.session_id for s in filtered], ["s_v1_h10", "s_v1_h12"])

    def test_scenario_2_bulk_requires_valid_gcs_uri_and_selected_ids(self) -> None:
        """Invalid non-gs path or empty selected_ids raises ValueError."""
        store = self._build_store()
        runner = OfflineEvaluationRunner(store)

        with self.assertRaises(ValueError):
            runner.run_bulk_experiment(
                BulkExperimentConfig(
                    experiment_name="bad_uri",
                    source_type="sessions",
                    selected_ids=("s_v1_h10",),
                    output_private_data_path="/tmp/local/path",
                )
            )

        with self.assertRaises(ValueError):
            runner.run_bulk_experiment(
                BulkExperimentConfig(
                    experiment_name="empty_ids",
                    source_type="sessions",
                    selected_ids=(),
                    output_private_data_path="gs://eval-bucket/out",
                )
            )

    def test_scenario_3_traces_vs_sessions_granularity(self) -> None:
        """Traces source scores single turns cleanly while Sessions catches goal failure."""
        store = self._build_store()
        runner = OfflineEvaluationRunner(store)

        trace_run = runner.run_bulk_experiment(
            BulkExperimentConfig(
                experiment_name="traces_check",
                source_type="traces",
                selected_ids=("t_b1", "t_b2"),
                output_private_data_path="gs://eval-bucket/traces.json",
                metrics=DEFAULT_CORE_METRICS,
            )
        )
        session_run = runner.run_bulk_experiment(
            BulkExperimentConfig(
                experiment_name="session_check",
                source_type="sessions",
                selected_ids=("s_v1_h12",),
                output_private_data_path="gs://eval-bucket/session.json",
                metrics=DEFAULT_CORE_METRICS + ("Agent Multi-Turn Task Success",),
            )
        )

        self.assertEqual(trace_run["metric_averages"]["Agent Final Response Quality"], 1.0)
        self.assertEqual(session_run["metric_averages"]["Agent Multi-Turn Task Success"], 0.0)

    def test_scenario_4_adhoc_evaluate_grades_one_session_on_demand(self) -> None:
        """Ad-hoc evaluate inspects one conversation and reveals failing task success."""
        store = self._build_store()
        runner = OfflineEvaluationRunner(store)
        res = runner.run_adhoc_session_eval(session_id="s_v1_h12")

        self.assertEqual(res["mode"], "adhoc_session_evaluate")
        self.assertEqual(res["turn_count"], 2)
        self.assertEqual(res["metric_scores"]["Agent Final Response Quality"], 1.0)
        self.assertEqual(res["metric_scores"]["Agent Multi-Turn Task Success"], 0.0)

    def test_scenario_5_customizing_default_metrics_in_bulk_config(self) -> None:
        """Appending multi-turn metric extends default 4 metrics cleanly."""
        store = self._build_store()
        runner = OfflineEvaluationRunner(store)
        report = runner.run_bulk_experiment(
            BulkExperimentConfig(
                experiment_name="custom_bulk",
                source_type="sessions",
                selected_ids=("s_v1_h10", "s_v1_h12"),
                output_private_data_path="gs://eval-bucket/custom.json",
                metrics=DEFAULT_CORE_METRICS + ("Agent Multi-Turn Task Success",),
            )
        )
        self.assertEqual(len(report["metric_averages"]), 5)
        self.assertEqual(report["metric_averages"]["Agent Multi-Turn Task Success"], 0.5)

    def test_demo_runs_cleanly(self) -> None:
        """Verify offline eval launcher demo runs cleanly end-to-end."""
        out = run_demo()
        self.assertEqual(out["filtered_v1_ids"], ["sess_v1_ok", "sess_v1_compound_bug"])
        self.assertEqual(out["bulk_metric_averages"]["Agent Multi-Turn Task Success"], 0.5)
        self.assertEqual(
            out["adhoc_single_session"]["metric_scores"]["Agent Multi-Turn Task Success"],
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
