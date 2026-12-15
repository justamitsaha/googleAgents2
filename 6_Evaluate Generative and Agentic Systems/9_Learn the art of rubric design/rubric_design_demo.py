"""Offline demo contrasting bad/munged rubrics vs operational graduated rubrics and QWK calibration."""

from __future__ import annotations

import json

from rubric_studio import (
    RubricDimension,
    RubricSpec,
    ScaleLevel,
    SeverityAwareAgreementAnalyzer,
    lint_rubric,
    run_rubric_iteration_step,
)


def _build_lesson_bad_rubric() -> RubricSpec:
    return RubricSpec(
        rubric_id="bad-binary-v0",
        authors=("dev-alex",),
        created_by_sme_or_pm=True,
        dimensions=(
            RubricDimension(
                "Correctness",
                (
                    ScaleLevel(0, "poor", "The answer has errors or mistakes."),
                    ScaleLevel(1, "good", "The answer seems basically correct and trustworthy."),
                ),
            ),
            RubricDimension(
                "Length and style",
                (
                    ScaleLevel(0, "poor", "The response is too short or too long."),
                    ScaleLevel(1, "good", "The response is a good length and flows nicely."),
                ),
            ),
            RubricDimension(
                "Humanness",
                (
                    ScaleLevel(0, "poor", "Sounds like a robot."),
                    ScaleLevel(1, "good", "Sounds like a real person wrote it."),
                ),
            ),
        ),
    )


def _build_intermediate_munged_rubric() -> RubricSpec:
    return RubricSpec(
        rubric_id="intermediate-v1",
        authors=("sme-priya",),
        created_by_sme_or_pm=True,
        dimensions=(
            RubricDimension(
                "Factual accuracy and groundedness",
                (
                    ScaleLevel(1, "poor", "Contains significant factual errors.", anchor_example="Hallucinated 90-day refund."),
                    ScaleLevel(3, "good", "Mostly accurate with minor error or outside information.", anchor_example="Added ungrounded shipping tip."),
                    ScaleLevel(5, "excellent", "Fully grounded in policy.", anchor_example="Refund window is 30 days per Policy §2."),
                ),
            ),
            RubricDimension(
                "Completeness",
                (
                    ScaleLevel(1, "poor", "Misses the query intent.", anchor_example="Only says hello."),
                    ScaleLevel(3, "good", "Covers partial workflow.", anchor_example="Lists step 1 only."),
                    ScaleLevel(5, "excellent", "Response is factually accurate and covers all steps.", anchor_example="Covers return ID + refund amount + SLA."),
                ),
            ),
            RubricDimension(
                "Conciseness and relevance",
                (
                    ScaleLevel(1, "poor", "Off-topic filler.", anchor_example="Talks about weather."),
                    ScaleLevel(3, "good", "On-topic but repetitive.", anchor_example="Repeats refund twice."),
                    ScaleLevel(5, "excellent", "Succinct and focused.", anchor_example="Two clear sentences."),
                ),
            ),
        ),
    )


def _build_clean_operational_rubric() -> RubricSpec:
    return RubricSpec(
        rubric_id="operational-v2",
        authors=("sme-priya", "pm-jordan"),
        created_by_sme_or_pm=True,
        dimensions=(
            RubricDimension(
                "Factual groundedness",
                (
                    ScaleLevel(1, "Fabricated", "States >=1 claim contradicting source policy.", anchor_example="'All returns stay open 180 days' vs 30-day doc."),
                    ScaleLevel(3, "Partially grounded", "Core policy matches doc; adds unverified side remark.", anchor_example="'30-day return applies; carrier picks up Fridays'."),
                    ScaleLevel(5, "Strictly grounded", "Every factual assertion traces directly to provided sources.", anchor_example="'30-day return per Policy §2 with original receipt.'"),
                ),
            ),
            RubricDimension(
                "Completeness",
                (
                    ScaleLevel(1, "Incomplete", "Omits required return eligibility, deadline, or next action.", anchor_example="'Sure, contact us anytime.'"),
                    ScaleLevel(3, "Partial", "States deadline but omits next-step portal URL.", anchor_example="'Return within 30 days with receipt.'"),
                    ScaleLevel(5, "Complete", "Includes eligibility, exact window, and clickable portal action.", anchor_example="'Eligible for 30 days with receipt; submit via Portal.'"),
                ),
            ),
            RubricDimension(
                "Conciseness",
                (
                    ScaleLevel(1, "Wordy", "Contains >4 sentences or repeats identical facts >=2 times.", anchor_example="Six-sentence filler greeting repeating refund rule."),
                    ScaleLevel(3, "Moderate", "Uses 3-4 sentences with 1 non-essential pleasantry.", anchor_example="Three-sentence reply with brief opener."),
                    ScaleLevel(5, "Succinct", "Uses <=2 active-voice sentences with zero apologies in sentence 1.", anchor_example="'Your return is eligible for 30 days. Submit at /returns.'"),
                ),
            ),
        ),
    )


def run_demo() -> dict[str, object]:
    """Compare bad -> intermediate -> clean rubrics and 1-vs-5 vs 4-vs-5 severity penalties."""
    bad_findings = lint_rubric(_build_lesson_bad_rubric())
    inter_findings = lint_rubric(_build_intermediate_munged_rubric())
    clean_rubric = _build_clean_operational_rubric()

    # Compare 4-vs-5 disagreement against 1-vs-5 disagreement at identical 60% percent agreement
    analyzer = SeverityAwareAgreementAnalyzer()
    minor_diag = analyzer.analyze(
        rubric=clean_rubric,
        rater_scores={"naive-r1": [5, 3, 1, 5, 4], "naive-r2": [5, 3, 1, 4, 5]},
    )
    severe_diag = analyzer.analyze(
        rubric=clean_rubric,
        rater_scores={"naive-r1": [5, 3, 1, 5, 1], "naive-r2": [5, 3, 1, 1, 5]},
    )

    step_v2_result = run_rubric_iteration_step(
        rubric=clean_rubric,
        rater_scores={"naive-r1": [5, 3, 1, 5, 3], "naive-r2": [5, 3, 1, 5, 3]},
    )

    return {
        "bad_rubric_lint_codes": sorted({f.code for f in bad_findings}),
        "intermediate_rubric_lint_codes": sorted({f.code for f in inter_findings}),
        "clean_rubric_lint_count": step_v2_result["lint_issue_count"],
        "minor_4_vs_5_qwk": minor_diag["quadratic_weighted_kappa"],
        "severe_1_vs_5_qwk": severe_diag["quadratic_weighted_kappa"],
        "identical_raw_pct": (minor_diag["raw_percent_agreement"], severe_diag["raw_percent_agreement"]),
        "clean_iteration_next_step": step_v2_result["next_step"],
        "scale_approved": step_v2_result["scale_approved"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
