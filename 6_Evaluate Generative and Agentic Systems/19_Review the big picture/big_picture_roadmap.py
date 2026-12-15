"""Offline synthesis of the 9-step evaluation roadmap and enterprise quality principles."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Callable, Iterable


ROADMAP_STEPS: dict[int, str] = {
    1: "Translate key performance indicators (KPIs)",
    2: "Vibe out",
    3: "Begin human annotation",
    4: "Establish deterministic metrics",
    5: "Construct structured rubrics",
    6: "Calibrate autoraters",
    7: "Analyze system internals",
    8: "Simulate data",
    9: "Deploy and monitor",
}

DEFAULT_PII_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


@dataclass(frozen=True)
class ViabilityResult:
    """Result of evaluating accuracy, latency SLA, and business ROI gates."""

    viable: bool
    accuracy: float
    latency_ms: int
    monthly_cost_usd: float
    monthly_value_usd: float
    net_monthly_value_usd: float
    failed_gates: tuple[str, ...]


@dataclass
class EvaluationRoadmapTracker:
    """Tracks ordered execution and calibration prerequisites across Steps 1-9."""

    min_rubric_agreement: float = 0.80
    completed_steps: dict[int, str] = field(default_factory=dict)
    human_gold_count: int = 0
    rubric_agreement: float = 0.0
    autorater_calibrated: bool = False

    def complete_step(
        self,
        step_number: int,
        notes: str = "",
        *,
        human_gold_count: int | None = None,
        rubric_agreement: float | None = None,
    ) -> str:
        """Mark a roadmap step complete after verifying dependencies."""
        if step_number not in ROADMAP_STEPS:
            raise ValueError(f"Invalid roadmap step: {step_number}")
        if step_number > 1 and (step_number - 1) not in self.completed_steps:
            raise RuntimeError(
                f"Cannot complete Step {step_number} before Step {step_number - 1}."
            )
        if step_number == 3:
            count = human_gold_count if human_gold_count is not None else self.human_gold_count
            if count <= 0:
                raise RuntimeError("Step 3 requires at least 1 human gold annotation.")
            self.human_gold_count = count
        if step_number == 5 and rubric_agreement is not None:
            self.rubric_agreement = rubric_agreement
        if step_number == 6:
            self._ensure_calibration_ready()
            self.autorater_calibrated = True

        label = ROADMAP_STEPS[step_number]
        self.completed_steps[step_number] = notes or label
        return label

    def run_scaled_autorater(self, candidates: list[str]) -> list[dict[str, object]]:
        """Execute scaled Step 6 autorater evaluation only after Step 3 & Step 5 prerequisites."""
        self._ensure_calibration_ready()
        if not self.autorater_calibrated:
            raise RuntimeError("Cannot scale autorater before calibrating in Step 6.")
        return [{"candidate": item, "autorater_scored": True} for item in candidates]

    def progress_ratio(self) -> str:
        """Return fractional completion across all 9 roadmap steps."""
        return f"{len(self.completed_steps)}/{len(ROADMAP_STEPS)}"

    def _ensure_calibration_ready(self) -> None:
        if 3 not in self.completed_steps or self.human_gold_count <= 0:
            raise RuntimeError(
                "Step 6 blocked: complete Step 3 human gold baseline before calibrating autoraters."
            )
        if 5 not in self.completed_steps or self.rubric_agreement < self.min_rubric_agreement:
            raise RuntimeError(
                "Step 6 blocked: complete Step 5 structured rubrics with sufficient human agreement."
            )


@dataclass(frozen=True)
class EvalCandidate:
    """Candidate response plus optional trajectory trace metadata for Tier 1/3 & internals."""

    candidate_id: str
    text: str
    trajectory_steps: tuple[str, ...] = ()
    failed_tool: str | None = None


@dataclass(frozen=True)
class FunnelResult:
    """Per-candidate verdict from the 3-tier evaluation funnel."""

    candidate_id: str
    passed: bool
    decided_by_tier: int
    rejection_reason: str | None = None
    autorater_score: float | None = None
    failed_tool: str | None = None


@dataclass(frozen=True)
class FunnelSummary:
    """Aggregated counts proving Tier-1 cheap filters save Tier-3 autorater invocations."""

    total_candidates: int
    tier1_rejected: int
    autorater_calls: int
    passed_count: int
    results: tuple[FunnelResult, ...]


class ThreeTierEvaluatorFunnel:
    """Runs cheap Tier-1 deterministic filters before invoking Tier-3 calibrated autoraters."""

    def __init__(
        self,
        *,
        max_tokens: int = 80,
        pii_pattern: re.Pattern[str] = DEFAULT_PII_PATTERN,
        autorater_fn: Callable[[EvalCandidate], float] | None = None,
        pass_threshold: float = 0.75,
    ) -> None:
        self.max_tokens = max_tokens
        self.pii_pattern = pii_pattern
        self.autorater_fn = autorater_fn or (lambda item: 0.9 if item.failed_tool is None else 0.4)
        self.pass_threshold = pass_threshold

    def evaluate_batch(self, candidates: Iterable[EvalCandidate]) -> FunnelSummary:
        """Filter invalid candidates deterministically in Tier 1, then score survivors in Tier 3."""
        results: list[FunnelResult] = []
        tier1_rejected = 0
        autorater_calls = 0
        passed_count = 0

        for candidate in candidates:
            reason = self._check_tier1(candidate.text)
            if reason is not None:
                tier1_rejected += 1
                results.append(
                    FunnelResult(
                        candidate_id=candidate.candidate_id,
                        passed=False,
                        decided_by_tier=1,
                        rejection_reason=reason,
                        failed_tool=candidate.failed_tool,
                    )
                )
                continue

            autorater_calls += 1
            score = self.autorater_fn(candidate)
            passed = score >= self.pass_threshold
            if passed:
                passed_count += 1
            results.append(
                FunnelResult(
                    candidate_id=candidate.candidate_id,
                    passed=passed,
                    decided_by_tier=3,
                    rejection_reason=None if passed else "autorater_below_threshold",
                    autorater_score=score,
                    failed_tool=candidate.failed_tool,
                )
            )

        return FunnelSummary(
            total_candidates=len(results),
            tier1_rejected=tier1_rejected,
            autorater_calls=autorater_calls,
            passed_count=passed_count,
            results=tuple(results),
        )

    def _check_tier1(self, text: str) -> str | None:
        tokens = text.split()
        if not tokens:
            return "empty_output"
        if len(tokens) > self.max_tokens:
            return f"exceeds_max_tokens:{len(tokens)}>{self.max_tokens}"
        if self.pii_pattern.search(text):
            return "pii_detected"
        return None


def evaluate_enterprise_viability(
    *,
    accuracy: float,
    latency_ms: int,
    max_latency_ms: int,
    monthly_cost_usd: float,
    monthly_value_usd: float,
    min_accuracy: float = 0.90,
) -> ViabilityResult:
    """Enforce accuracy alongside latency SLA and business-value ROI trade-offs."""
    failed: list[str] = []
    if accuracy < min_accuracy:
        failed.append("accuracy_below_min")
    if latency_ms > max_latency_ms:
        failed.append("latency_exceeds_sla")
    if monthly_cost_usd >= monthly_value_usd:
        failed.append("negative_or_zero_roi")

    return ViabilityResult(
        viable=not failed,
        accuracy=accuracy,
        latency_ms=latency_ms,
        monthly_cost_usd=monthly_cost_usd,
        monthly_value_usd=monthly_value_usd,
        net_monthly_value_usd=round(monthly_value_usd - monthly_cost_usd, 2),
        failed_gates=tuple(failed),
    )


def build_audience_reports(
    summary: FunnelSummary,
    viability: ViabilityResult,
) -> dict[str, dict[str, object]]:
    """Separate executive system readiness KPIs from engineering trajectory/tool hill-climbing data."""
    pass_rate = (
        round(summary.passed_count / summary.total_candidates, 4)
        if summary.total_candidates
        else 0.0
    )

    tool_failures: dict[str, int] = {}
    tier1_reasons: dict[str, int] = {}
    trajectory_failure_ids: list[str] = []

    for item in summary.results:
        if item.decided_by_tier == 1 and item.rejection_reason:
            tier1_reasons[item.rejection_reason] = tier1_reasons.get(item.rejection_reason, 0) + 1
        if item.failed_tool:
            tool_failures[item.failed_tool] = tool_failures.get(item.failed_tool, 0) + 1
            trajectory_failure_ids.append(item.candidate_id)

    stakeholder_report: dict[str, object] = {
        "overall_pass_rate": pass_rate,
        "deployment_ready": viability.viable and pass_rate >= 0.6,
        "roi_summary": {
            "monthly_cost_usd": viability.monthly_cost_usd,
            "monthly_value_usd": viability.monthly_value_usd,
            "net_monthly_value_usd": viability.net_monthly_value_usd,
        },
    }

    engineering_report: dict[str, object] = {
        "tier1_filter_breakdown": tier1_reasons,
        "autorater_calls_saved": summary.tier1_rejected,
        "tool_failure_breakdown": tool_failures,
        "trajectory_failure_ids": trajectory_failure_ids,
        "viability_failed_gates": list(viability.failed_gates),
    }

    return {
        "stakeholder": stakeholder_report,
        "engineering": engineering_report,
    }


@dataclass
class QualityFlywheel:
    """Models Step 8 synthetic gap simulation + Step 9 phased rollout feeding regression coverage."""

    regression_dataset: list[str] = field(default_factory=list)
    rollout_stages: list[dict[str, object]] = field(default_factory=list)
    iteration: int = 0

    def simulate_edge_cases(self, scenarios: Iterable[str]) -> int:
        """Step 8: synthesize uncovered scenarios (privacy, cold-start, rare failures)."""
        added = 0
        for item in scenarios:
            if item not in self.regression_dataset:
                self.regression_dataset.append(item)
                added += 1
        return added

    def deploy_phase(
        self,
        *,
        traffic_percent: int,
        observed_failure_traces: Iterable[str],
    ) -> dict[str, object]:
        """Step 9: record phased rollout telemetry and convert failure traces into eval coverage."""
        self.iteration += 1
        new_cases = 0
        for trace in observed_failure_traces:
            if trace not in self.regression_dataset:
                self.regression_dataset.append(trace)
                new_cases += 1

        snapshot = {
            "iteration": self.iteration,
            "traffic_percent": traffic_percent,
            "new_cases_added": new_cases,
            "total_regression_cases": len(self.regression_dataset),
        }
        self.rollout_stages.append(snapshot)
        return snapshot
