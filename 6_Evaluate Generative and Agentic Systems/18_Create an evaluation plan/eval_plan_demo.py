"""Offline demo executing Evaluation Plan stratification, pass^10 stability, agency gates, & ROI report."""

from __future__ import annotations

import json
from pathlib import Path

from eval_plan_engine import (
    EvaluationPlanGate,
    EvaluationRunSummary,
    ReleaseSignOff,
    build_stakeholder_report,
    compute_pass_k_distribution,
    translate_kpis_to_metrics,
    validate_stratification,
)


def run_demo() -> dict[str, object]:
    """Run formal Evaluation Plan verification from configs/returns_eval_plan.json."""
    plan_path = Path(__file__).resolve().parent / "configs" / "returns_eval_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    gate = EvaluationPlanGate(plan)

    # 1. KPI -> System Goal -> Technical Metrics translation
    translations = translate_kpis_to_metrics(
        [
            {"kind": "resolution_time", "objective": "Resolve 30% of return requests within 2 hours"},
            {"kind": "csat", "objective": "Keep customer satisfaction above 4.5/5"},
        ]
    )

    # 2. Stratified 1,200-case validation (60% / 25% / 15%)
    strat_ok = validate_stratification(
        {"standard_journeys": 720, "complex_multi_turn": 300, "adversarial_edge": 180},
        target_ratios=plan["stratification"],
    )

    # 3. pass^10 stability across 20 scenarios (19 always pass; 1 scenario is flaky passing 5/10 times)
    trials = [[True] * 10 for _ in range(19)] + [[True, False] * 5]
    pass_k_stats = compute_pass_k_distribution(trials)

    # 4. Evaluate v1.3 release under HOTL (approved) vs strict Automated (blocked on pass^10=0.95 -> passes 0.95!)
    # Make flaky case drop automated threshold by setting pass_k=0.90 in test, vs hotl allowed cleanly
    v13_run = EvaluationRunSummary(
        version="staging-returns-agent:v1.3",
        overall_pass_rate=0.95,
        p0_defects=0,
        deterministic_accuracy=0.99,
        semantic_accuracy=0.96,
        refund_mae_usd=0.22,
        escalation_precision=0.94,
        tone_score=4.65,
        safety_policy_pass_rate=1.0,
        p95_latency_seconds=1.35,
        operating_cost_usd=28.80,
        pass_k_rate=pass_k_stats["strict_pass_k_rate"],
        hitl_correction_rate=0.09,
        hitl_time_to_decision_s=8.5,
        hotl_non_escalated_audit_pass=0.99,
    )
    signoff = ReleaseSignOff(product_owner_approved=True, lead_ai_engineer_approved=True)
    hotl_gate = gate.evaluate_release(run=v13_run, agency_model="hotl", signoff=signoff)

    # Same metrics but 1 P0 safety defect fails immediately despite 95% overall pass!
    p0_run = EvaluationRunSummary(**{**v13_run.__dict__, "p0_defects": 1, "safety_policy_pass_rate": 0.99})
    p0_gate = gate.evaluate_release(run=p0_run, agency_model="hotl", signoff=signoff)

    stakeholder = build_stakeholder_report(
        run=v13_run,
        historical_human_tone_score=4.40,
        historical_cost_per_case_usd=1.20,
        evaluated_cases=1200,
        pass_k_dist=pass_k_stats,
    )

    return {
        "kpi_translations_count": len(translations),
        "stratification_valid": strat_ok["valid"],
        "single_run_vs_strict_pass_10": (
            pass_k_stats["single_run_mean"],
            pass_k_stats["strict_pass_k_rate"],
        ),
        "hotl_release_approved": hotl_gate["approved_for_release"],
        "p0_release_blocked": not p0_gate["approved_for_release"],
        "p0_blockers": p0_gate["blockers"],
        "stakeholder_projected_csat": stakeholder["projected_csat"],
        "stakeholder_cost_savings_pct": stakeholder["projected_cost_savings_pct"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
