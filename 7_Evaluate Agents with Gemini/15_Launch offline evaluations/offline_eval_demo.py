"""Offline demo of bulk New Experiment filtering and Traces > Session ad-hoc eval."""

from __future__ import annotations

import json

from offline_eval_launcher import (
    DEFAULT_CORE_METRICS,
    BulkExperimentConfig,
    CapturedSession,
    CapturedTrace,
    OfflineEvaluationRunner,
    OfflineTelemetryStore,
)


def run_demo() -> dict[str, object]:
    """Run filtered bulk evaluation across Sessions and ad-hoc single-session diagnosis."""
    store = OfflineTelemetryStore()

    # v1 conversations at hours 11 and 13 (inside target [10, 14]) + outside v1/v2 data
    store.add_session(
        CapturedSession(
            session_id="sess_v1_ok",
            version_id="v1",
            hour_utc=11,
            traces=(
                CapturedTrace("t1", "sess_v1_ok", "v1", 11),
                CapturedTrace("t2", "sess_v1_ok", "v1", 11),
            ),
            goal_reached=True,
        )
    )
    store.add_session(
        CapturedSession(
            session_id="sess_v1_compound_bug",
            version_id="v1",
            hour_utc=13,
            # Every single turn is individually clean, yet cross-turn assumption fails goal!
            traces=(
                CapturedTrace("t3", "sess_v1_compound_bug", "v1", 13),
                CapturedTrace("t4", "sess_v1_compound_bug", "v1", 13),
            ),
            goal_reached=False,
        )
    )
    store.add_session(
        CapturedSession(
            session_id="sess_v2_late",
            version_id="v2",
            hour_utc=16,
            traces=(CapturedTrace("t5", "sess_v2_late", "v2", 16),),
            goal_reached=True,
        )
    )

    runner = OfflineEvaluationRunner(store)
    filtered_v1_sessions = store.filter_sessions(version_id="v1", hour_range=(10, 14))

    bulk_report = runner.run_bulk_experiment(
        BulkExperimentConfig(
            experiment_name="v1_midday_audit",
            source_type="sessions",
            selected_ids=tuple(s.session_id for s in filtered_v1_sessions),
            output_private_data_path="gs://gcp-support-evals/bulk/v1_midday_audit.json",
            metrics=DEFAULT_CORE_METRICS + ("Agent Multi-Turn Task Success",),
        )
    )

    adhoc_report = runner.run_adhoc_session_eval(session_id="sess_v1_compound_bug")

    return {
        "filtered_v1_ids": [s.session_id for s in filtered_v1_sessions],
        "bulk_metric_averages": bulk_report["metric_averages"],
        "adhoc_single_session": adhoc_report,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
