"""Offline human computation tools: task routing, SxS vs absolute, Kappa, Alpha, and calibration."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AnnotatorProfile:
    annotator_id: str
    is_sme: bool
    domain: str = "general"


@dataclass(frozen=True)
class TaskAssignment:
    task_id: str
    domain_risk: str  # low | high
    assigned_annotators: tuple[str, ...]
    session_minutes: int
    distribution_mode: str  # duplicate_work | peer_audit


class AnnotatorScheduler:
    """Routes evaluation tasks enforcing SME eligibility, duplicate work, and fatigue limits."""

    MAX_SESSION_MINUTES = 60

    def assign_task(
        self,
        *,
        task_id: str,
        domain_risk: str,
        annotators: list[AnnotatorProfile],
        session_minutes: int = 45,
        distribution_mode: str = "duplicate_work",
    ) -> TaskAssignment:
        if session_minutes <= 0 or session_minutes > self.MAX_SESSION_MINUTES:
            raise ValueError(
                f"Session duration {session_minutes}m violates fatigue limit (must be 1..60 min)"
            )
        if domain_risk == "high" and not all(a.is_sme for a in annotators):
            raise PermissionError("High-risk domains require Subject Matter Expert (SME) annotators")
        if distribution_mode == "duplicate_work" and len(annotators) < 2:
            raise ValueError("duplicate_work requires at least 2 annotators per item")
        if distribution_mode not in ("duplicate_work", "peer_audit"):
            raise ValueError(f"Unsupported distribution_mode: {distribution_mode}")

        return TaskAssignment(
            task_id=task_id,
            domain_risk=domain_risk,
            assigned_annotators=tuple(a.annotator_id for a in annotators),
            session_minutes=session_minutes,
            distribution_mode=distribution_mode,
        )


@dataclass(frozen=True)
class PostEditSample:
    """Post-editing / correction task: records correction rate and bootstraps gold labels."""

    prompt: str
    model_draft: str
    edited_text: str

    @property
    def was_corrected(self) -> bool:
        return self.model_draft.strip() != self.edited_text.strip()


def bootstrap_gold_from_post_edits(samples: list[PostEditSample]) -> dict[str, Any]:
    """Compute human correction rate and emit golden dataset records from post-edited items."""
    if not samples:
        return {"correction_rate": 0.0, "golden_dataset": []}
    corrected_count = sum(1 for s in samples if s.was_corrected)
    golden = [{"prompt": s.prompt, "golden_label": s.edited_text} for s in samples]
    return {
        "correction_rate": round(corrected_count / len(samples), 4),
        "golden_dataset": golden,
    }


def evaluate_sxs_vs_absolute(
    *,
    score_a: int,
    score_b: int,
    min_acceptable_score: int = 4,
) -> dict[str, Any]:
    """Contrast Side-by-Side relative winner against absolute quality bar."""
    if score_a > score_b:
        sxs_winner = "A"
    elif score_b > score_a:
        sxs_winner = "B"
    else:
        sxs_winner = "TIE"

    winner_score = max(score_a, score_b)
    return {
        "sxs_winner": sxs_winner,
        "absolute_pass_a": score_a >= min_acceptable_score,
        "absolute_pass_b": score_b >= min_acceptable_score,
        "false_sxs_confidence": (sxs_winner != "TIE") and (winner_score < min_acceptable_score),
        "indeterminate_tie": sxs_winner == "TIE",
    }


def raw_percent_agreement(ratings_a: list[Any], ratings_b: list[Any]) -> float:
    """Compute naive percentage agreement without chance correction."""
    if len(ratings_a) != len(ratings_b) or not ratings_a:
        raise ValueError("ratings_a and ratings_b must be non-empty lists of equal length")
    matches = sum(1 for a, b in zip(ratings_a, ratings_b) if a == b)
    return round(matches / len(ratings_a), 4)


def cohens_kappa(ratings_a: list[Any], ratings_b: list[Any]) -> float:
    """Compute chance-corrected Cohen's Kappa between two annotators."""
    if len(ratings_a) != len(ratings_b) or not ratings_a:
        raise ValueError("ratings_a and ratings_b must be non-empty lists of equal length")
    n = len(ratings_a)
    po = sum(1 for a, b in zip(ratings_a, ratings_b) if a == b) / n
    counts_a = Counter(ratings_a)
    counts_b = Counter(ratings_b)
    categories = set(counts_a) | set(counts_b)
    pe = sum((counts_a[c] / n) * (counts_b[c] / n) for c in categories)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def krippendorffs_alpha(
    unit_ratings: list[list[Any]],
    *,
    metric: str = "nominal",  # nominal | interval
) -> float:
    """Compute Krippendorff's Alpha across multiple raters allowing missing (None) entries."""
    if metric not in ("nominal", "interval"):
        raise ValueError(f"Unsupported metric: {metric}")

    def _delta(c: Any, k: Any) -> float:
        if c == k:
            return 0.0
        if metric == "nominal":
            return 1.0
        return float((c - k) ** 2)

    coincidences: Counter[tuple[Any, Any]] = Counter()
    for ratings in unit_ratings:
        valid = [r for r in ratings if r is not None]
        m_u = len(valid)
        if m_u < 2:
            continue
        weight = 1.0 / (m_u - 1)
        for i, v1 in enumerate(valid):
            for j, v2 in enumerate(valid):
                if i != j:
                    coincidences[(v1, v2)] += weight

    total_n = sum(coincidences.values())
    if total_n <= 1.0:
        return 1.0

    marginal: Counter[Any] = Counter()
    for (c, _), cnt in coincidences.items():
        marginal[c] += cnt

    do = sum(cnt * _delta(c, k) for (c, k), cnt in coincidences.items()) / total_n
    categories = list(marginal.keys())
    de = sum(
        marginal[c] * marginal[k] * _delta(c, k) for c in categories for k in categories
    ) / (total_n * (total_n - 1.0))

    if de == 0.0:
        return 1.0 if do == 0.0 else 0.0
    return round(1.0 - (do / de), 4)


def calibrate_autorater(
    *,
    human_consensus: list[Any],
    autorater_predictions: list[Any],
    min_kappa: float = 0.70,
) -> dict[str, Any]:
    """Audit automated LLM judge calibration against human gold consensus labels."""
    kappa = cohens_kappa(human_consensus, autorater_predictions)
    pct = raw_percent_agreement(human_consensus, autorater_predictions)
    return {
        "kappa": kappa,
        "percent_agreement": pct,
        "calibrated": kappa >= min_kappa,
        "action": "approved_for_scale" if kappa >= min_kappa else "recalibrate_rubric_and_examples",
    }
