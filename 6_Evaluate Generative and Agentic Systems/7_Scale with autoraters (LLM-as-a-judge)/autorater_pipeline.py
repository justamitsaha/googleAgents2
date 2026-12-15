"""Offline model of Autorater Decision Tree, Bias Mitigations, Calibration, and Self-Consistency."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


DETERMINISTIC_ANTI_PATTERNS = frozenset({"json_validation", "math_equation", "regex_extraction"})


def choose_evaluation_method(
    *,
    deterministic_checks_exhausted: bool,
    long_term_prod_monitoring: bool,
    scale_justifies_rubric: bool,
    can_afford_human: bool,
    human_timeline_feasible: bool,
    task_kind: str = "open_ended",
) -> str:
    """Apply the lesson's 5-step decision tree + anti-pattern guardrails."""
    if task_kind in DETERMINISTIC_ANTI_PATTERNS or not deterministic_checks_exhausted:
        return "deterministic_checks"
    if long_term_prod_monitoring:
        return "autorater"
    if not scale_justifies_rubric:
        return "one_time_evaluation"
    if not can_afford_human:
        return "autorater"
    if human_timeline_feasible:
        return "human_computation"
    return "autorater"


@dataclass(frozen=True)
class CandidateOutput:
    """One model output carrying text, model_family, and base semantic quality score [0..1]."""

    text: str
    model_family: str
    base_quality: float


@dataclass(frozen=True)
class JudgeConfig:
    """Configuration enforcing non-zero default temperature and bias mitigations."""

    judge_families: tuple[str, ...] = ("gemini", "claude", "gpt")
    temperature: float = 0.7  # Default non-zero; temperature=0 harms human alignment & self-consistency
    use_position_swap: bool = True
    verbosity_penalty_per_excess_word: float = 0.015
    target_concise_words: int = 12
    self_preference_boost: float = 0.12

    def __post_init__(self) -> None:
        if self.temperature <= 0.0:
            raise ValueError(
                "Avoid temperature=0.0 on autoraters: it degrades alignment with human judgment and invalidates self-consistency"
            )
        if not self.judge_families:
            raise ValueError("At least one judge family is required")


class BiasMitigatedAutorater:
    """Pairwise SxS + Absolute autorater countering position, verbosity, and self-preference biases."""

    def __init__(self, config: JudgeConfig | None = None) -> None:
        self.config = config or JudgeConfig()

    def _raw_judge_score(
        self,
        *,
        judge_family: str,
        candidate: CandidateOutput,
        slot_bias: float,
        apply_verbosity_mitigation: bool,
    ) -> float:
        word_count = len(candidate.text.split())
        verbosity_bias = min(0.25, 0.006 * max(0, word_count - self.config.target_concise_words))
        family_bias = (
            self.config.self_preference_boost if judge_family == candidate.model_family else 0.0
        )
        penalty = (
            self.config.verbosity_penalty_per_excess_word * max(0, word_count - self.config.target_concise_words)
            if apply_verbosity_mitigation
            else 0.0
        )
        return candidate.base_quality + slot_bias + verbosity_bias + family_bias - penalty

    def compare_pairwise(
        self,
        output_a: CandidateOutput,
        output_b: CandidateOutput,
        *,
        slot1_bias: float = 0.15,
    ) -> dict[str, Any]:
        """Score A vs B using position swapping, verbosity penalty, and multi-model panel voting."""
        orders = ("AB", "BA") if self.config.use_position_swap else ("AB",)
        order_winners: dict[str, str] = {}

        for order in orders:
            panel_votes: list[str] = []
            for family in self.config.judge_families:
                if order == "AB":
                    score_a = self._raw_judge_score(
                        judge_family=family,
                        candidate=output_a,
                        slot_bias=slot1_bias,
                        apply_verbosity_mitigation=True,
                    )
                    score_b = self._raw_judge_score(
                        judge_family=family,
                        candidate=output_b,
                        slot_bias=0.0,
                        apply_verbosity_mitigation=True,
                    )
                else:
                    score_a = self._raw_judge_score(
                        judge_family=family,
                        candidate=output_a,
                        slot_bias=0.0,
                        apply_verbosity_mitigation=True,
                    )
                    score_b = self._raw_judge_score(
                        judge_family=family,
                        candidate=output_b,
                        slot_bias=slot1_bias,
                        apply_verbosity_mitigation=True,
                    )

                if abs(score_a - score_b) < 1e-6:
                    panel_votes.append("TIE")
                elif score_a > score_b:
                    panel_votes.append("A")
                else:
                    panel_votes.append("B")

            counts = Counter(panel_votes)
            if counts["A"] > counts["B"]:
                order_winners[order] = "A"
            elif counts["B"] > counts["A"]:
                order_winners[order] = "B"
            else:
                order_winners[order] = "TIE"

        if self.config.use_position_swap:
            win_ab = order_winners["AB"]
            win_ba = order_winners["BA"]
            position_bias_detected = (win_ab != win_ba) and ("TIE" not in (win_ab, win_ba))
            final_winner = win_ab if win_ab == win_ba else "TIE"
        else:
            position_bias_detected = False
            final_winner = order_winners["AB"]

        return {
            "final_winner": final_winner,
            "order_winners": order_winners,
            "position_bias_detected": position_bias_detected,
        }


def run_calibration_workflow(
    *,
    dataset_ids: list[str],
    human_agreement_score: float,
    human_consensus: list[str],
    autorater_predictions: list[str],
    min_human_agreement: float = 0.70,
    min_autorater_alignment: float = 0.75,
) -> dict[str, Any]:
    """Execute the 5-step human-autorater calibration workflow cleanly."""
    if not dataset_ids or len(human_consensus) != len(dataset_ids) or len(autorater_predictions) != len(dataset_ids):
        raise ValueError("dataset_ids, human_consensus, and autorater_predictions must share identical non-empty length")

    # Step 2: Must establish human rubric agreement BEFORE trusting autorater alignment
    if human_agreement_score < min_human_agreement:
        return {
            "stage_blocked": "step_2_human_rubric_agreement",
            "approved_for_scale": False,
            "alignment_rate": None,
            "recommended_action": "refine_rubric_with_human_annotators",
        }

    # Step 4: Compare autorater ratings vs human consensus
    matches = sum(1 for h, a in zip(human_consensus, autorater_predictions) if h == a)
    alignment = round(matches / len(dataset_ids), 4)
    disagreed_ids = [did for did, h, a in zip(dataset_ids, human_consensus, autorater_predictions) if h != a]

    approved = alignment >= min_autorater_alignment
    return {
        "stage_blocked": None if approved else "step_4_alignment_check",
        "approved_for_scale": approved,
        "alignment_rate": alignment,
        "disagreed_item_ids": disagreed_ids,
        "recommended_action": (
            "deploy_calibrated_autorater" if approved else "restrict_autorater_scope_or_hill_climb"
        ),
    }


def evaluate_self_consistency(
    *,
    repeated_runs_per_item: list[list[str]],
    temperature: float,
    min_consistency_rate: float = 0.75,
) -> dict[str, Any]:
    """Steps for rubric self-consistency over 5-10 repeated runs at non-zero default temperature."""
    if temperature <= 0.0:
        raise ValueError("Self-consistency check requires temperature > 0.0 (temperature=0 makes runs artificially identical)")
    if not repeated_runs_per_item:
        raise ValueError("repeated_runs_per_item cannot be empty")
    for idx, runs in enumerate(repeated_runs_per_item):
        if not (5 <= len(runs) <= 10):
            raise ValueError(f"Item {idx} has {len(runs)} runs; lesson prescribes 5 to 10 runs")

    per_item_consistency: list[float] = []
    unstable_indices: list[int] = []
    for idx, runs in enumerate(repeated_runs_per_item):
        top_count = Counter(runs).most_common(1)[0][1]
        rate = top_count / len(runs)
        per_item_consistency.append(round(rate, 4))
        if rate < min_consistency_rate:
            unstable_indices.append(idx)

    avg_consistency = round(sum(per_item_consistency) / len(per_item_consistency), 4)
    return {
        "avg_consistency_rate": avg_consistency,
        "rubric_consistent": avg_consistency >= min_consistency_rate and not unstable_indices,
        "unstable_item_indices": unstable_indices,
    }
