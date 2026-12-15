"""Offline demo tracing the e-commerce refund/return chatbot across all 6 EDD stages."""

from __future__ import annotations

import json
from pathlib import Path

from edd_lifecycle import (
    EvaluationRunMetrics,
    KpiGoal,
    PreLaunchGate,
    ProductionInteractionLog,
    ProductionMonitor,
    build_kpi_capability_plan,
    compare_hill_climb,
    recommended_evaluator_strategy,
)


def run_demo() -> dict[str, object]:
    """Walk an e-commerce refund chatbot from KPI mapping to hill climb and failure feedback loop."""
    plan = json.loads(
        (Path(__file__).resolve().parent / "configs" / "prelaunch_plan.json").read_text(encoding="utf-8")
    )

    # Stage 1 & 2: Organizational goal -> measurable capabilities
    kpi = KpiGoal(**plan["organizational_kpi"])
    cap_plan = build_kpi_capability_plan(kpi)

    # Stage 3 -> 4: Baseline evaluation after HITL + subagent redesign
    gate = PreLaunchGate(plan["thresholds"])
    baseline = EvaluationRunMetrics(
        version="baseline-v1",
        return_f1=0.91,
        refund_mae=0.35,
        handoff_precision=0.72,  # Fails threshold 0.90
        helpfulness_score=4.3,
        passed_guardrails=25,
        total_guardrails=25,
        ab_csat=4.2,
    )
    baseline_gate = gate.evaluate(baseline)

    # Stage 5: Optimize routing instructions & escalation triggers, then hill climb
    tuned_v2 = EvaluationRunMetrics(
        version="tuned-v2",
        return_f1=0.94,
        refund_mae=0.28,
        handoff_precision=0.93,
        helpfulness_score=4.6,
        passed_guardrails=25,
        total_guardrails=25,
        ab_csat=4.6,
    )
    hill_diff = compare_hill_climb(baseline, tuned_v2)
    tuned_gate = gate.evaluate(tuned_v2)

    # Stage 6: Post-launch production telemetry + closed failure-loop feed to offline golden dataset
    monitor = ProductionMonitor(max_correction_rate=plan["monitoring"]["max_agent_correction_rate"])
    prod_logs = [
        ProductionInteractionLog("prod-101", "Exchange opened earbuds after 40 days", True, True),
        ProductionInteractionLog("prod-102", "Standard unopened book refund", False, False),
        ProductionInteractionLog("prod-103", "Damaged courier box photo + partial bundle", True, True),
        ProductionInteractionLog("prod-104", "Order cancellation within 10 minutes", False, False),
    ]
    telemetry = monitor.analyze_telemetry(prod_logs)
    offline_golden = [{"id": "gold-1", "prompt_summary": "Normal 14-day return"}]
    new_golden_added = monitor.feed_failures_to_golden_set(offline_golden, telemetry["candidate_failures"])

    return {
        "mapped_metrics": cap_plan["mapped_metrics"],
        "baseline_ready": baseline_gate.ready_for_launch,
        "baseline_blockers": list(baseline_gate.blockers),
        "tuned_ready": tuned_gate.ready_for_launch,
        "handoff_precision_delta": hill_diff["deltas"]["handoff_precision_delta"],
        "accepted_hill_climb": hill_diff["accepted_hill_climb"],
        "prod_correction_rate": telemetry["agent_correction_rate"],
        "prod_re_evaluate_alert": telemetry["re_evaluate_alert"],
        "new_golden_cases_added": new_golden_added,
        "offline_golden_total": len(offline_golden),
        "deploy_evaluator_heavy_judge": recommended_evaluator_strategy("deploy_monitor")[
            "heavy_llm_judge_per_event"
        ],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
