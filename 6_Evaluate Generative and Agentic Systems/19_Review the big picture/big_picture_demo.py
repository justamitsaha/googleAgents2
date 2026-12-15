"""Offline demonstration of the end-to-end 9-step evaluation roadmap."""

from __future__ import annotations

import json

from big_picture_roadmap import (
    EvalCandidate,
    EvaluationRoadmapTracker,
    QualityFlywheel,
    ThreeTierEvaluatorFunnel,
    build_audience_reports,
    evaluate_enterprise_viability,
)


def run_demo() -> dict[str, object]:
    """Run all 9 steps, verify calibration gates, 3-tier funnel, viability, and flywheel."""
    tracker = EvaluationRoadmapTracker()

    # Steps 1-2
    tracker.complete_step(1, "Mapped support deflection KPIs to hill-climbing accuracy >= 0.90")
    tracker.complete_step(2, "Ran initial vibes and drafted Evaluation Plan v1")

    # Confirm Step 6 fails if attempted before Step 3 human gold + Step 5 rubric agreement
    premature_scaling_blocked = False
    try:
        tracker.run_scaled_autorater(["sample candidate"])
    except RuntimeError:
        premature_scaling_blocked = True

    # Steps 3-6
    tracker.complete_step(3, "Collected 50 human gold annotations", human_gold_count=50)
    tracker.complete_step(4, "Configured token bound and PII deterministic filters")
    tracker.complete_step(5, "Calibrated structured rubric against human labels", rubric_agreement=0.88)
    tracker.complete_step(6, "Calibrated autorater before scaling")
    scaled_checks = tracker.run_scaled_autorater(["calibrated_case_1", "calibrated_case_2"])

    # Step 7 + 3-tier funnel + stakeholder/engineering split
    candidates = [
        EvalCandidate("c1", "Reset your password via Account Settings > Security.", ("lookup", "respond")),
        EvalCandidate("c2", "Contact john.doe@example.com for private records.", ("lookup", "respond")),
        EvalCandidate("c3", "word " * 100, ("lookup", "respond")),
        EvalCandidate("c4", "Billing lookup timed out during refund verification.", ("billing_api",), "billing_api"),
        EvalCandidate("c5", "Order #412 shipped and arrives tomorrow.", ("order_lookup", "respond")),
    ]
    funnel = ThreeTierEvaluatorFunnel(max_tokens=80)
    summary = funnel.evaluate_batch(candidates)

    slow_viability = evaluate_enterprise_viability(
        accuracy=0.96,
        latency_ms=3500,
        max_latency_ms=2000,
        monthly_cost_usd=600.0,
        monthly_value_usd=2000.0,
    )
    viable_release = evaluate_enterprise_viability(
        accuracy=0.95,
        latency_ms=900,
        max_latency_ms=2000,
        monthly_cost_usd=400.0,
        monthly_value_usd=2000.0,
    )
    reports = build_audience_reports(summary, viable_release)

    tracker.complete_step(7, "Audited trajectory and billing_api tool failure breakdown")

    # Steps 8-9 Quality Flywheel
    flywheel = QualityFlywheel()
    tracker.complete_step(8, "Simulated cold-start and privacy edge cases")
    simulated_added = flywheel.simulate_edge_cases(
        ["rare_currency_rounding_edge_case", "pii_leakage_prompt_injection"]
    )
    tracker.complete_step(9, "Executed phased canary + production telemetry loop")
    canary_phase = flywheel.deploy_phase(
        traffic_percent=10,
        observed_failure_traces=["prod_trace_timeout_billing_api"],
    )
    ga_phase = flywheel.deploy_phase(
        traffic_percent=100,
        observed_failure_traces=["prod_trace_multi_turn_locale_mismatch"],
    )

    return {
        "roadmap_progress": tracker.progress_ratio(),
        "premature_scaling_blocked": premature_scaling_blocked,
        "scaled_autorater_count": len(scaled_checks),
        "funnel_tier1_rejected": summary.tier1_rejected,
        "funnel_autorater_calls": summary.autorater_calls,
        "slow_viable": slow_viability.viable,
        "viable_release": viable_release.viable,
        "stakeholder_report": reports["stakeholder"],
        "engineering_report": reports["engineering"],
        "flywheel": {
            "simulated_added": simulated_added,
            "canary_total_cases": canary_phase["total_regression_cases"],
            "ga_total_cases": ga_phase["total_regression_cases"],
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
