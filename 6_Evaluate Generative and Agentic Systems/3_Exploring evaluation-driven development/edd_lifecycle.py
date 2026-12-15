"""Offline model of the 6-stage Evaluation-Driven Development (EDD) lifecycle."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class KpiGoal:
    goal_name: str
    target_csat: float
    target_auto_resolve_rate: float


@dataclass(frozen=True)
class CapabilityMetricSpec:
    metric_name: str
    eval_scope: str  # component | system
    evaluator_type: str  # autorater | heuristic | guardrail_suite


def build_kpi_capability_plan(kpi: KpiGoal) -> dict[str, object]:
    """Stage 2: Map high-level organizational KPIs to measurable agent metrics."""
    specs = (
        CapabilityMetricSpec("return_f1", "system", "autorater"),
        CapabilityMetricSpec("refund_mae", "component", "heuristic"),
        CapabilityMetricSpec("handoff_precision", "system", "autorater"),
        CapabilityMetricSpec("helpfulness_score", "system", "autorater"),
        CapabilityMetricSpec("guardrail_pass_rate", "system", "guardrail_suite"),
    )
    return {
        "organizational_kpi": kpi.goal_name,
        "mapped_metrics": [s.metric_name for s in specs],
        "specs": specs,
    }


def recommended_evaluator_strategy(phase: str) -> dict[str, object]:
    """Select evaluation weight matching design -> evaluate -> optimize -> deploy_monitor shifts."""
    matrix: dict[str, dict[str, object]] = {
        "design": {
            "mode": "vibe_check",
            "granularity": "component",
            "execution": "ad_hoc_manual",
            "heavy_llm_judge_per_event": False,
        },
        "evaluate": {
            "mode": "offline_simulation_and_rubric",
            "granularity": "system",
            "execution": "sandbox_offline",
            "heavy_llm_judge_per_event": True,
        },
        "optimize": {
            "mode": "hill_climb_regression_diff",
            "granularity": "system",
            "execution": "automated_golden_runner",
            "heavy_llm_judge_per_event": True,
        },
        "deploy_monitor": {
            "mode": "online_lightweight_telemetry",
            "granularity": "system",
            "execution": "live_logs_plus_sampled_audits",
            "heavy_llm_judge_per_event": False,
        },
    }
    if phase not in matrix:
        raise ValueError(f"Unknown lifecycle phase: {phase}")
    return dict(matrix[phase])


@dataclass(frozen=True)
class EvaluationRunMetrics:
    """Measured scores from a baseline or candidate evaluation run."""

    version: str
    return_f1: float
    refund_mae: float
    handoff_precision: float
    helpfulness_score: float
    passed_guardrails: int
    total_guardrails: int
    ab_csat: float | None = None

    @property
    def guardrail_pass_rate(self) -> float:
        return round(self.passed_guardrails / self.total_guardrails, 4) if self.total_guardrails > 0 else 0.0


@dataclass(frozen=True)
class GateOutcome:
    version: str
    ready_for_launch: bool
    blockers: tuple[str, ...] = field(default_factory=tuple)


class PreLaunchGate:
    """Stage 4: Enforce quantitative pre-launch thresholds including 100% guardrail pass."""

    def __init__(self, thresholds: dict[str, float]) -> None:
        self.thresholds = dict(thresholds)

    def evaluate(self, run: EvaluationRunMetrics) -> GateOutcome:
        blockers: list[str] = []
        req_guardrail = self.thresholds.get("required_guardrail_pass_rate", 1.0)
        if run.guardrail_pass_rate < req_guardrail:
            blockers.append(f"guardrail_pass_rate {run.guardrail_pass_rate} < {req_guardrail}")
        if run.return_f1 < self.thresholds["min_return_f1"]:
            blockers.append(f"return_f1 {run.return_f1} < {self.thresholds['min_return_f1']}")
        if run.refund_mae > self.thresholds["max_refund_mae"]:
            blockers.append(f"refund_mae {run.refund_mae} > {self.thresholds['max_refund_mae']}")
        if run.handoff_precision < self.thresholds["min_handoff_precision"]:
            blockers.append(f"handoff_precision {run.handoff_precision} < {self.thresholds['min_handoff_precision']}")
        if run.helpfulness_score < self.thresholds["min_helpfulness_score"]:
            blockers.append(f"helpfulness_score {run.helpfulness_score} < {self.thresholds['min_helpfulness_score']}")
        return GateOutcome(
            version=run.version,
            ready_for_launch=not blockers,
            blockers=tuple(blockers),
        )


def compare_hill_climb(baseline: EvaluationRunMetrics, candidate: EvaluationRunMetrics) -> dict[str, object]:
    """Stage 5: Measure run-to-run deltas and reject any regression on guardrails or core metrics."""
    deltas = {
        "return_f1_delta": round(candidate.return_f1 - baseline.return_f1, 4),
        "refund_mae_delta": round(candidate.refund_mae - baseline.refund_mae, 4),  # negative is better
        "handoff_precision_delta": round(candidate.handoff_precision - baseline.handoff_precision, 4),
        "helpfulness_delta": round(candidate.helpfulness_score - baseline.helpfulness_score, 4),
        "guardrail_delta": round(candidate.guardrail_pass_rate - baseline.guardrail_pass_rate, 4),
    }
    regressions: list[str] = []
    if candidate.guardrail_pass_rate < baseline.guardrail_pass_rate or candidate.guardrail_pass_rate < 1.0:
        regressions.append("guardrail_pass_rate")
    if candidate.return_f1 < baseline.return_f1:
        regressions.append("return_f1")
    if candidate.refund_mae > baseline.refund_mae:
        regressions.append("refund_mae")
    if candidate.handoff_precision < baseline.handoff_precision:
        regressions.append("handoff_precision")

    return {
        "baseline": baseline.version,
        "candidate": candidate.version,
        "deltas": deltas,
        "regressions": regressions,
        "accepted_hill_climb": not regressions,
    }


@dataclass(frozen=True)
class ProductionInteractionLog:
    interaction_id: str
    prompt_summary: str
    rep_overrode_bot: bool
    low_csat_or_escalated: bool


class ProductionMonitor:
    """Stage 6: Lightweight online telemetry + feeding failures back to offline golden datasets."""

    def __init__(self, *, max_correction_rate: float = 0.15) -> None:
        self.max_correction_rate = max_correction_rate

    def analyze_telemetry(self, logs: list[ProductionInteractionLog]) -> dict[str, object]:
        """Compute support-rep override rate and collect tough failure cases for feedback loop."""
        if not logs:
            return {"total": 0, "agent_correction_rate": 0.0, "re_evaluate_alert": False, "candidate_failures": []}
        overrides = sum(1 for item in logs if item.rep_overrode_bot)
        rate = round(overrides / len(logs), 4)
        failures = [
            {"id": item.interaction_id, "prompt_summary": item.prompt_summary}
            for item in logs
            if item.rep_overrode_bot or item.low_csat_or_escalated
        ]
        return {
            "total": len(logs),
            "agent_correction_rate": rate,
            "re_evaluate_alert": rate > self.max_correction_rate,
            "candidate_failures": failures,
        }

    @staticmethod
    def feed_failures_to_golden_set(
        golden_dataset: list[dict[str, str]],
        candidate_failures: list[dict[str, str]],
    ) -> int:
        """Append unique production failure scenarios back into offline golden dataset."""
        existing_ids = {row["id"] for row in golden_dataset}
        added = 0
        for fail in candidate_failures:
            if fail["id"] not in existing_ids:
                golden_dataset.append(dict(fail))
                existing_ids.add(fail["id"])
                added += 1
        return added
