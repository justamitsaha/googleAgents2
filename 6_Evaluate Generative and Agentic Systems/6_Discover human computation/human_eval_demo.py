"""Offline demo of annotator routing, SxS vs absolute, skewed Kappa, Krippendorff Alpha, & calibration."""

from __future__ import annotations

import json

from human_computation import (
    AnnotatorProfile,
    AnnotatorScheduler,
    PostEditSample,
    bootstrap_gold_from_post_edits,
    calibrate_autorater,
    cohens_kappa,
    evaluate_sxs_vs_absolute,
    krippendorffs_alpha,
    raw_percent_agreement,
)


def run_demo() -> dict[str, object]:
    """Demonstrate human computation controls, IRR traps, and autorater calibration."""
    # 1. SME routing + fatigue check + post-editing golden bootstrap
    scheduler = AnnotatorScheduler()
    assignment = scheduler.assign_task(
        task_id="med-audit-1",
        domain_risk="high",
        annotators=[
            AnnotatorProfile("sme-md-1", is_sme=True, domain="medical"),
            AnnotatorProfile("sme-md-2", is_sme=True, domain="medical"),
        ],
        session_minutes=45,
        distribution_mode="duplicate_work",
    )
    boot = bootstrap_gold_from_post_edits(
        [
            PostEditSample("Dosage?", "Take 500mg", "Take 250mg with food"),
            PostEditSample("Hours?", "Open 9-5", "Open 9-5"),
        ]
    )

    # 2. Relative SxS warning when both options are poor
    sxs_poor = evaluate_sxs_vs_absolute(score_a=2, score_b=1, min_acceptable_score=4)

    # 3. Skewed prevalence trap: 90% percent agreement yet near-zero chance-corrected Kappa
    rater_1 = ["pass"] * 18 + ["fail", "pass"]
    rater_2 = ["pass"] * 18 + ["pass", "fail"]
    skewed_pct = raw_percent_agreement(rater_1, rater_2)
    skewed_kappa = cohens_kappa(rater_1, rater_2)

    # 4. Multi-rater Krippendorff's Alpha (with None missing cells) before & after rubric refinement
    ambiguous_matrix = [
        [1, 5, 2, None],
        [4, 1, 5, 3],
        [2, 4, None, 1],
        [5, 2, 1, 4],
    ]
    aligned_matrix = [
        [5, 5, 4, None],
        [1, 1, 2, 1],
        [4, 4, None, 4],
        [2, 2, 2, 3],
    ]
    alpha_before = krippendorffs_alpha(ambiguous_matrix, metric="interval")
    alpha_after = krippendorffs_alpha(aligned_matrix, metric="interval")

    # 5. Autorater calibration against human consensus
    human_gold = ["pass", "fail", "pass", "pass", "fail", "fail", "pass", "fail"]
    weak_judge = ["pass", "pass", "pass", "fail", "pass", "fail", "pass", "pass"]
    strong_judge = ["pass", "fail", "pass", "pass", "fail", "fail", "pass", "pass"]

    return {
        "assigned_annotators": list(assignment.assigned_annotators),
        "post_edit_correction_rate": boot["correction_rate"],
        "sxs_false_confidence_on_poor_pair": sxs_poor["false_sxs_confidence"],
        "skewed_raw_percent": skewed_pct,
        "skewed_cohens_kappa": skewed_kappa,
        "krippendorff_alpha_ambiguous": alpha_before,
        "krippendorff_alpha_aligned": alpha_after,
        "weak_autorater": calibrate_autorater(human_consensus=human_gold, autorater_predictions=weak_judge),
        "strong_autorater": calibrate_autorater(human_consensus=human_gold, autorater_predictions=strong_judge),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
