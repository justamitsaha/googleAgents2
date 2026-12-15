"""Offline toolkit for Rubric Linting, Operational Definitions, Severity-Weighted Agreement, and Iteration."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


VAGUE_PHRASES = (
    "seems basically",
    "good length",
    "flows nicely",
    "sounds like a robot",
    "sounds professional",
    "high quality",
    "too long or wordy",
    "too short or too long",
    "outside information",
    "significant",
    "minor error",
    "more comprehensive",
    "strongly agree",
)


@dataclass(frozen=True)
class ScaleLevel:
    """Single level on a rubric criterion scale with operational rules and concrete anchor."""

    score: int
    label: str
    definition: str
    anchor_example: str | None = None


@dataclass(frozen=True)
class RubricDimension:
    """One atomic quality dimension with graduated rating levels."""

    name: str
    levels: tuple[ScaleLevel, ...]


@dataclass(frozen=True)
class RubricSpec:
    """Complete evaluation rubric plus author provenance."""

    rubric_id: str
    authors: tuple[str, ...]
    created_by_sme_or_pm: bool
    dimensions: tuple[RubricDimension, ...]


@dataclass(frozen=True)
class LintFinding:
    code: str
    dimension: str
    detail: str


def lint_rubric(rubric: RubricSpec) -> list[LintFinding]:
    """Audit a rubric against the lesson's operationalization & anti-pattern rules."""
    findings: list[LintFinding] = []
    dim_names_lower = [d.name.lower() for d in rubric.dimensions]

    if not rubric.created_by_sme_or_pm:
        findings.append(
            LintFinding(
                code="delegated_to_non_sme",
                dimension="rubric_metadata",
                detail="Initial rubric drafting must be led by SMEs/dev/PMs, not generic crowd pools.",
            )
        )

    for dim in rubric.dimensions:
        if len(dim.levels) < 3:
            findings.append(
                LintFinding(
                    code="binary_scale_too_rigid",
                    dimension=dim.name,
                    detail=f"Only {len(dim.levels)} level(s); use >= 3 graduated levels instead of binary pass/fail.",
                )
            )

        # Criterion munging check (e.g., "Conciseness and relevance", "Length and style")
        if " and " in dim.name.lower() and not any(
            dim.name.lower().startswith(p) for p in ("factual accuracy and groundedness",)
        ):
            findings.append(
                LintFinding(
                    code="criterion_munging",
                    dimension=dim.name,
                    detail=f"Split composite dimension '{dim.name}' into separate orthogonal criteria.",
                )
            )

        missing_anchors = [lvl.score for lvl in dim.levels if not (lvl.anchor_example and lvl.anchor_example.strip())]
        if missing_anchors:
            findings.append(
                LintFinding(
                    code="missing_concrete_anchors",
                    dimension=dim.name,
                    detail=f"Levels {missing_anchors} lack concrete reference output examples.",
                )
            )

        combined_defs = " ".join(lvl.definition.lower() for lvl in dim.levels)
        for phrase in VAGUE_PHRASES:
            if phrase in combined_defs:
                findings.append(
                    LintFinding(
                        code="vague_subjective_wording",
                        dimension=dim.name,
                        detail=f"Replace unoperationalized phrase '{phrase}' with measurable observable cues.",
                    )
                )

        # Cross-criterion duplication check (e.g., Completeness mentioning "factually accurate")
        for other_name in dim_names_lower:
            if other_name == dim.name.lower():
                continue
            head_word = other_name.split()[0]
            if head_word == "factual" and "factually accurate" in combined_defs:
                findings.append(
                    LintFinding(
                        code="cross_criterion_duplication",
                        dimension=dim.name,
                        detail=f"'{dim.name}' duplicates '{other_name}' via 'factually accurate'.",
                    )
                )

    return findings


def quadratic_weighted_kappa(
    ratings_a: list[int],
    ratings_b: list[int],
    *,
    min_score: int = 1,
    max_score: int = 5,
) -> float:
    """Compute severity-weighted agreement where |1-5|^2 penalizes 16x more than |4-5|^2."""
    if len(ratings_a) != len(ratings_b) or not ratings_a:
        raise ValueError("ratings_a and ratings_b must be non-empty equal-length integer lists")
    span = max(1, max_score - min_score)
    n = len(ratings_a)
    levels = list(range(min_score, max_score + 1))

    obs = Counter(zip(ratings_a, ratings_b))
    hist_a = Counter(ratings_a)
    hist_b = Counter(ratings_b)

    num = 0.0
    den = 0.0
    for r in levels:
        for c in levels:
            weight = ((r - c) / span) ** 2
            o_rc = obs.get((r, c), 0) / n
            e_rc = (hist_a.get(r, 0) / n) * (hist_b.get(c, 0) / n)
            num += weight * o_rc
            den += weight * e_rc

    if den == 0.0:
        return 1.0 if num == 0.0 else 0.0
    return round(1.0 - (num / den), 4)


class SeverityAwareAgreementAnalyzer:
    """Evaluates naive-rater agreement incorporating severity, rater bias, and commonality."""

    def analyze(
        self,
        *,
        rubric: RubricSpec,
        rater_scores: dict[str, list[int]],
        min_score: int = 1,
        max_score: int = 5,
    ) -> dict[str, Any]:
        if len(rater_scores) < 2:
            raise ValueError("At least 2 annotators are required")
        raters = list(rater_scores.keys())
        overlap = set(raters) & set(rubric.authors)
        if overlap:
            raise ValueError(
                f"Agreement validation requires naive annotators independent from authors: {sorted(overlap)}"
            )

        r1, r2 = rater_scores[raters[0]], rater_scores[raters[1]]
        if len(r1) != len(r2) or not r1:
            raise ValueError("All raters must score the exact same non-empty item batch")

        raw_pct = round(sum(1 for a, b in zip(r1, r2) if a == b) / len(r1), 4)
        qwk = quadratic_weighted_kappa(r1, r2, min_score=min_score, max_score=max_score)

        mean_by_rater = {
            name: round(sum(scores) / len(scores), 3) for name, scores in rater_scores.items()
        }
        all_scores = [s for scores in rater_scores.values() for s in scores]
        mid_score = (min_score + max_score) // 2
        middle_commonality = round(all_scores.count(mid_score) / len(all_scores), 4)

        return {
            "raw_percent_agreement": raw_pct,
            "quadratic_weighted_kappa": qwk,
            "mean_score_by_rater": mean_by_rater,
            "rater_lenient_harsh_spread": round(max(mean_by_rater.values()) - min(mean_by_rater.values()), 3),
            "middle_rating_commonality": middle_commonality,
        }


def run_rubric_iteration_step(
    *,
    rubric: RubricSpec,
    rater_scores: dict[str, list[int]],
    min_qwk: float = 0.75,
) -> dict[str, Any]:
    """Execute Steps 1-5 of the Rubric Iteration Process."""
    findings = lint_rubric(rubric)
    agreement = SeverityAwareAgreementAnalyzer().analyze(rubric=rubric, rater_scores=rater_scores)
    qwk = agreement["quadratic_weighted_kappa"]

    if not findings and qwk >= min_qwk:
        next_step = "step_4_scale_up_annotation"
        approved = True
    else:
        next_step = "step_5_refine_rubric_and_retest"
        approved = False

    return {
        "rubric_id": rubric.rubric_id,
        "lint_issue_count": len(findings),
        "lint_codes": sorted({f.code for f in findings}),
        "raw_percent_agreement": agreement["raw_percent_agreement"],
        "quadratic_weighted_kappa": qwk,
        "rater_spread": agreement["rater_lenient_harsh_spread"],
        "scale_approved": approved,
        "next_step": next_step,
    }
