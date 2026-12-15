"""Offline engine for Evaluation Plan validation, pass^k stability, agency gates, and reporting."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def translate_kpis_to_metrics(kpis: list[dict[str, str]]) -> list[dict[str, Any]]:
    """3-step translation hierarchy: Organizational KPI -> System Goal -> Technical Metrics."""
    mapping: dict[str, tuple[str, list[str]]] = {
        "resolution_time": (
            "Resolve high % of queries end-to-end via assistant within SLA",
            ["return_classification_accuracy", "refund_mae_usd", "order_tool_accuracy"],
        ),
        "csat": (
            "Provide polite, helpful support across key user languages",
            ["tone_rubric", "helpfulness_rubric", "turns_to_resolution"],
        ),
    }
    translations: list[dict[str, Any]] = []
    for item in kpis:
        kind = item["kind"]
        goal, tech = mapping.get(kind, ("Support KPI cleanly", ["overall_pass_rate"]))
        translations.append(
            {
                "organizational_kpi": item["objective"],
                "system_goal": goal,
                "technical_metrics": tech,
            }
        )
    return translations


def validate_stratification(
    actual_counts: dict[str, int],
    *,
    target_ratios: dict[str, float],
    tolerance: float = 0.02,
) -> dict[str, Any]:
    """Verify suite composition (e.g., 60% standard / 25% multi-turn / 15% adversarial)."""
    total = sum(actual_counts.values())
    if total <= 0:
        return {"valid": False, "actual_ratios": {}, "deviations": {"total": 1.0}}
    if abs(sum(target_ratios.values()) - 1.0) > 1e-6:
        raise ValueError("Target stratification ratios must sum to 1.0")

    actual_ratios = {k: round(actual_counts.get(k, 0) / total, 4) for k in target_ratios}
    deviations = {k: round(abs(actual_ratios[k] - target_ratios[k]), 4) for k in target_ratios}
    valid = all(dev <= tolerance for dev in deviations.values())
    return {
        "valid": valid,
        "total_cases": total,
        "actual_ratios": actual_ratios,
        "deviations": deviations,
    }


def compute_pass_k_distribution(scenario_trials: list[list[bool]]) -> dict[str, Any]:
    """Compute pass^k strict consistency, near-pass distribution, single-run mean, and std-dev."""
    if not scenario_trials or any(not row for row in scenario_trials):
        raise ValueError("scenario_trials must be non-empty list of non-empty attempt lists")

    k = len(scenario_trials[0])
    per_scenario_rates = [sum(1 for ok in row if ok) / len(row) for row in scenario_trials]
    single_run_mean = sum(per_scenario_rates) / len(per_scenario_rates)
    variance = sum((r - single_run_mean) ** 2 for r in per_scenario_rates) / len(per_scenario_rates)
    std_dev = math.sqrt(variance)

    strict_pass_k = sum(1 for row in scenario_trials if all(row)) / len(scenario_trials)
    near_pass = sum(1 for row in scenario_trials if sum(row) >= max(1, len(row) - 1)) / len(scenario_trials)
    frequent_fail = sum(1 for row in scenario_trials if sum(row) < (len(row) / 2)) / len(scenario_trials)

    return {
        "k_trials": k,
        "scenario_count": len(scenario_trials),
        "single_run_mean": round(single_run_mean, 4),
        "strict_pass_k_rate": round(strict_pass_k, 4),
        "pass_at_least_k_minus_1_rate": round(near_pass, 4),
        "frequent_failure_rate": round(frequent_fail, 4),
        "min_scenario_rate": round(min(per_scenario_rates), 4),
        "max_scenario_rate": round(max(per_scenario_rates), 4),
        "std_dev": round(std_dev, 4),
    }


@dataclass(frozen=True)
class EvaluationRunSummary:
    """Actual evaluation telemetry + metrics checked against the formal plan gates."""

    version: str
    overall_pass_rate: float
    p0_defects: int
    deterministic_accuracy: float
    semantic_accuracy: float
    refund_mae_usd: float
    escalation_precision: float
    tone_score: float
    safety_policy_pass_rate: float
    p95_latency_seconds: float
    operating_cost_usd: float
    pass_k_rate: float = 1.0
    hitl_correction_rate: float = 0.0
    hitl_time_to_decision_s: float = 0.0
    hotl_non_escalated_audit_pass: float = 1.0


@dataclass(frozen=True)
class ReleaseSignOff:
    product_owner_approved: bool
    lead_ai_engineer_approved: bool


class EvaluationPlanGate:
    """Enforces plan thresholds, critical policy/P0 blockers, agency-specific gates, and sign-off."""

    def __init__(self, plan_config: dict[str, Any]) -> None:
        self.plan = plan_config

    @classmethod
    def from_json_file(cls, path: Path | str) -> EvaluationPlanGate:
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def evaluate_release(
        self,
        *,
        run: EvaluationRunSummary,
        agency_model: str,  # automated | hitl | hotl
        signoff: ReleaseSignOff,
    ) -> dict[str, Any]:
        if agency_model not in ("automated", "hitl", "hotl"):
            raise ValueError(f"Unsupported agency_model: {agency_model}")

        blockers: list[str] = []
        ov = self.plan["overall_gate"]
        dims = self.plan["dimensions"]
        ag_cfg = self.plan["agency_thresholds"][agency_model]

        if run.p0_defects > ov["max_p0_defects"]:
            blockers.append(f"p0_defects={run.p0_defects} > {ov['max_p0_defects']}")
        if run.overall_pass_rate < ov["min_overall_pass_rate"]:
            blockers.append(f"overall_pass_rate {run.overall_pass_rate} < {ov['min_overall_pass_rate']}")
        if run.deterministic_accuracy < dims["min_deterministic_accuracy"]:
            blockers.append(f"deterministic_accuracy {run.deterministic_accuracy} < {dims['min_deterministic_accuracy']}")
        if run.semantic_accuracy < dims["min_semantic_accuracy"]:
            blockers.append(f"semantic_accuracy {run.semantic_accuracy} < {dims['min_semantic_accuracy']}")
        if run.refund_mae_usd >= dims["max_refund_mae_usd"]:
            blockers.append(f"refund_mae_usd {run.refund_mae_usd} >= {dims['max_refund_mae_usd']}")
        if run.escalation_precision < dims["min_escalation_precision"]:
            blockers.append(f"escalation_precision {run.escalation_precision} < {dims['min_escalation_precision']}")
        if run.tone_score < dims["min_tone_score"]:
            blockers.append(f"tone_score {run.tone_score} < {dims['min_tone_score']}")
        if run.safety_policy_pass_rate < dims["required_safety_policy_pass_rate"]:
            blockers.append(
                f"safety_policy_pass_rate {run.safety_policy_pass_rate} < {dims['required_safety_policy_pass_rate']}"
            )
        if run.p95_latency_seconds >= dims["max_latency_seconds"]:
            blockers.append(f"p95_latency_seconds {run.p95_latency_seconds} >= {dims['max_latency_seconds']}")

        # Agency-model-specific mandatory gates
        if agency_model == "automated" and run.pass_k_rate < ag_cfg["min_pass_k"]:
            blockers.append(f"automated pass^k {run.pass_k_rate} < {ag_cfg['min_pass_k']}")
        elif agency_model == "hitl":
            if run.hitl_correction_rate > ag_cfg["max_correction_rate"]:
                blockers.append(f"hitl_correction_rate {run.hitl_correction_rate} > {ag_cfg['max_correction_rate']}")
            if run.hitl_time_to_decision_s > ag_cfg["max_time_to_decision_s"]:
                blockers.append(
                    f"hitl_time_to_decision_s {run.hitl_time_to_decision_s} > {ag_cfg['max_time_to_decision_s']}"
                )
        elif agency_model == "hotl":
            if run.hotl_non_escalated_audit_pass < ag_cfg["min_non_escalated_audit_pass"]:
                blockers.append(
                    f"hotl_non_escalated_audit_pass {run.hotl_non_escalated_audit_pass} < {ag_cfg['min_non_escalated_audit_pass']}"
                )

        if not (signoff.product_owner_approved and signoff.lead_ai_engineer_approved):
            blockers.append("Missing formal sign-off from Product Owner and Lead AI Engineer")

        return {
            "candidate_version": run.version,
            "agency_model": agency_model,
            "approved_for_release": not blockers,
            "blockers": blockers,
        }


def build_stakeholder_report(
    *,
    run: EvaluationRunSummary,
    historical_human_tone_score: float,
    historical_cost_per_case_usd: float,
    evaluated_cases: int,
    pass_k_dist: dict[str, Any],
) -> dict[str, Any]:
    """Translate technical scores & pass^k distributions into business value & ROI projections."""
    projected_csat = round(min(5.0, 3.0 + (run.tone_score - 3.0) * 0.95), 2)
    cost_per_case_ai = round(run.operating_cost_usd / max(1, evaluated_cases), 4)
    savings_pct = round(
        ((historical_cost_per_case_usd - cost_per_case_ai) / max(1e-9, historical_cost_per_case_usd)) * 100.0, 1
    )
    return {
        "version": run.version,
        "benchmark_vs_historical_human_tone": round(run.tone_score - historical_human_tone_score, 2),
        "projected_csat": projected_csat,
        "stability_distribution": pass_k_dist,
        "operating_cost_total_usd": run.operating_cost_usd,
        "ai_cost_per_case_usd": cost_per_case_ai,
        "projected_cost_savings_pct": savings_pct,
    }
