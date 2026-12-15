"""Offline demo tracing offline safety gates, online blindspot discovery, and the 5-step Quality Flywheel."""

from __future__ import annotations

import json

from quality_flywheel import (
    AgentBuild,
    GoldenCase,
    OfflineEvaluationGate,
    OnlineTelemetryRecord,
    QualityFlywheel,
)


def _sample_arm(
    variant: str,
    n: int,
    *,
    conv_every: int,
    esc_every: int | None,
) -> list[OnlineTelemetryRecord]:
    rows: list[OnlineTelemetryRecord] = []
    for i in range(1, n + 1):
        rows.append(
            OnlineTelemetryRecord(
                session_id=f"{variant}-{i}",
                variant=variant,
                raw_query="Order checkup",
                turn_count=3,
                sentiment_score=0.4,
                manual_escalation=(esc_every is not None and i % esc_every == 0),
                thumbs_up=True,
                autorater_flagged=False,
                converted=(i % conv_every == 0),
            )
        )
    return rows


def run_demo() -> dict[str, object]:
    """Run one complete turn of the 5-step Quality Flywheel across offline and online environments."""
    gate = OfflineEvaluationGate(min_pass_rate=0.90)
    flywheel = QualityFlywheel()

    golden_set = [
        GoldenCase("g1", "std_return", "Return unopened item", "standard_qa"),
        GoldenCase("g2", "shipping_eta", "Track shipment", "standard_qa"),
    ]
    v1 = AgentBuild("v1", frozenset({"standard_qa"}))
    v1_offline_initial = gate.evaluate(v1, golden_set)
    flywheel.require_offline_pass_before_deploy(v1_offline_initial)

    # Production telemetry reveals an emergent blind spot (promo stack edge case + user PII)
    live_logs = [
        OnlineTelemetryRecord(
            session_id="prod-1",
            variant="v1",
            raw_query="Stack promo code VIP20? Email bob@cymbal.example",
            turn_count=11,
            sentiment_score=-0.4,
            manual_escalation=True,
            thumbs_up=False,
            autorater_flagged=True,
            converted=False,
            failure_signature="promo_stack_bug",
            required_capability="promo_stacking",
        ),
        OnlineTelemetryRecord(
            session_id="prod-2",
            variant="v1",
            raw_query="Track package #123",
            turn_count=3,
            sentiment_score=0.7,
            manual_escalation=False,
            thumbs_up=True,
            autorater_flagged=False,
            converted=True,
        ),
    ]
    flagged = flywheel.capture_online_failures(live_logs)
    enrich_summary = flywheel.extract_and_add_to_offline(flagged, golden_set)

    # Re-running offline eval catches v1's blind spot; v_broken is blocked from live rollout
    v1_after_enrich = gate.evaluate(v1, golden_set)
    try:
        flywheel.require_offline_pass_before_deploy(v1_after_enrich)
        v1_redeploy_blocked = False
    except PermissionError:
        v1_redeploy_blocked = True

    # Step 4: Safe offline hill climbing produces v2 cleanly
    v2 = AgentBuild("v2", frozenset({"standard_qa", "promo_stacking"}))
    v2_offline = gate.evaluate(v2, golden_set)
    flywheel.require_offline_pass_before_deploy(v2_offline)

    # Step 5: Early small A/B test waits cleanly, full traffic confirms KPI lift & escalation drop
    early_ab = flywheel.verify_online_ab_rollout(
        control_records=_sample_arm("v1", 5, conv_every=2, esc_every=5),
        treatment_records=_sample_arm("v2", 5, conv_every=2, esc_every=None),
        min_samples_per_arm=20,
    )
    mature_ab = flywheel.verify_online_ab_rollout(
        control_records=_sample_arm("v1", 30, conv_every=5, esc_every=5),  # 20% conv, 20% esc
        treatment_records=_sample_arm("v2", 30, conv_every=2, esc_every=30),  # 50% conv, ~3% esc
        min_samples_per_arm=20,
    )

    return {
        "v1_initial_offline_pass_rate": v1_offline_initial["pass_rate"],
        "captured_online_failures": len(flagged),
        "sanitized_added_query": golden_set[-1].query,
        "v1_exposed_blindspot_pass_rate": v1_after_enrich["pass_rate"],
        "v1_redeploy_blocked": v1_redeploy_blocked,
        "v2_hill_climbed_offline_pass_rate": v2_offline["pass_rate"],
        "early_ab_status": early_ab["status"],
        "mature_ab_result": mature_ab,
        "enrich_added_count": enrich_summary["added_count"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
