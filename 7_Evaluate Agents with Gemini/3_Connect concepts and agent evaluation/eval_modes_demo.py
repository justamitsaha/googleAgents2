"""Offline demo showing engine parity, offline CI/CD gating, and online monitoring."""

from __future__ import annotations

import json

from eval_engine_entrypoints import (
    COURSE_STAGE_MAP,
    ConsoleWizardEntryPoint,
    GeminiSDKEntryPoint,
    OnlineMonitorScheduler,
    SessionSample,
    UnifiedGeminiEvalEngine,
    recommend_evaluation_plan,
)


def run_demo() -> dict[str, object]:
    """Run identical data through Wizard and SDK, CI gate, and scheduled online monitor."""
    engine = UnifiedGeminiEvalEngine()
    wizard = ConsoleWizardEntryPoint(engine)
    sdk = GeminiSDKEntryPoint(engine, min_ci_pass_rate=0.80)
    monitor = OnlineMonitorScheduler(engine, min_pass_rate=0.80)

    offline_dataset = [
        SessionSample("off_1", "captured", True, True),
        SessionSample("off_2", "simulated", True, True),
        SessionSample("off_3", "captured", False, True),
    ]

    wizard_res = wizard.run_new_experiment_wizard(offline_dataset, cadence="ad_hoc")
    sdk_res = sdk.run_offline_experiment(offline_dataset)
    ci_res, ci_passed = sdk.run_ci_regression_gate(offline_dataset)

    healthy_tick = monitor.run_scheduled_tick(
        tick_label="hour_01",
        sampler=lambda: [
            SessionSample("live_1", "live_traffic", True, True),
            SessionSample("live_2", "live_traffic", True, True),
        ],
    )
    drifted_tick = monitor.run_scheduled_tick(
        tick_label="hour_02",
        sampler=lambda: [
            SessionSample("live_3", "live_traffic", True, True),
            SessionSample("live_4", "live_traffic", False, False),
        ],
    )

    return {
        "parity_exact_match": wizard_res.per_session_passed == sdk_res.per_session_passed,
        "wizard_pass_rate": wizard_res.pass_rate,
        "sdk_pass_rate": sdk_res.pass_rate,
        "ci_gate": {"pass_rate": ci_res.pass_rate, "ci_passed": ci_passed},
        "online_ticks": [healthy_tick, drifted_tick],
        "lifecycle_routes": {
            stage: recommend_evaluation_plan(stage).console_surface
            for stage in ("dev_build", "ci_cd_release", "production_live")
        },
        "course_stages": len(COURSE_STAGE_MAP),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
