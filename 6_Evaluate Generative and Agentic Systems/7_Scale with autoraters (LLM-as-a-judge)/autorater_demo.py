"""Offline demo exercising decision tree, bias mitigations, calibration, and 5-10x self-consistency."""

from __future__ import annotations

import json

from autorater_pipeline import (
    BiasMitigatedAutorater,
    CandidateOutput,
    JudgeConfig,
    choose_evaluation_method,
    evaluate_self_consistency,
    run_calibration_workflow,
)


def run_demo() -> dict[str, object]:
    """Demonstrate routing, position swap, verbosity/family mitigations, calibration, and consistency."""
    # 1. Decision tree routing + anti-pattern handling
    route_json = choose_evaluation_method(
        deterministic_checks_exhausted=True,
        long_term_prod_monitoring=False,
        scale_justifies_rubric=True,
        can_afford_human=False,
        human_timeline_feasible=False,
        task_kind="json_validation",
    )
    route_prod_drift = choose_evaluation_method(
        deterministic_checks_exhausted=True,
        long_term_prod_monitoring=True,
        scale_justifies_rubric=True,
        can_afford_human=True,
        human_timeline_feasible=True,
    )
    route_small_human = choose_evaluation_method(
        deterministic_checks_exhausted=True,
        long_term_prod_monitoring=False,
        scale_justifies_rubric=True,
        can_afford_human=True,
        human_timeline_feasible=True,
    )

    # 2. Position bias neutralized on equal candidates under slot1_bias=0.15
    judge = BiasMitigatedAutorater(JudgeConfig())
    equal_a = CandidateOutput("Exact refund approved.", "gemini", base_quality=0.85)
    equal_b = CandidateOutput("Exact refund complete.", "gpt", base_quality=0.85)
    pos_res = judge.compare_pairwise(equal_a, equal_b, slot1_bias=0.15)

    # 3. Verbosity fluff loses to concise accuracy + panel overrides single-family preference
    concise_accurate = CandidateOutput("Refund approved within 5 days.", "claude", base_quality=0.92)
    bloated_fluff = CandidateOutput(
        "Thank you so very much for reaching out today regarding this matter of highest priority " * 2,
        "gemini",
        base_quality=0.68,
    )
    verb_res = judge.compare_pairwise(concise_accurate, bloated_fluff, slot1_bias=0.05)

    # 4. 5-step human calibration (fail on low human IRR vs pass after rubric fix)
    cal_fail_human = run_calibration_workflow(
        dataset_ids=["i1", "i2", "i3", "i4"],
        human_agreement_score=0.45,
        human_consensus=["pass", "fail", "pass", "pass"],
        autorater_predictions=["pass", "fail", "pass", "pass"],
    )
    cal_pass = run_calibration_workflow(
        dataset_ids=["i1", "i2", "i3", "i4"],
        human_agreement_score=0.85,
        human_consensus=["pass", "fail", "pass", "pass"],
        autorater_predictions=["pass", "fail", "pass", "pass"],
    )

    # 5. 6-run self-consistency check at default temperature=0.7
    consistency_res = evaluate_self_consistency(
        repeated_runs_per_item=[
            ["pass", "pass", "pass", "pass", "pass", "pass"],
            ["fail", "fail", "fail", "pass", "fail", "fail"],
        ],
        temperature=0.7,
    )

    return {
        "routes": {
            "json_check": route_json,
            "prod_monitoring": route_prod_drift,
            "affordable_fast_human": route_small_human,
        },
        "position_swap_tie": pos_res,
        "concise_beats_bloated_winner": verb_res["final_winner"],
        "calibration_blocked_low_human_irr": cal_fail_human["stage_blocked"],
        "calibration_approved_rate": cal_pass["alignment_rate"],
        "self_consistency": consistency_res,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
