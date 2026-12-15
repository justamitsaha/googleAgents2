"""Offline model of Offline vs Online Evaluation Gatekeeping and the 5-Step Quality Flywheel."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


@dataclass(frozen=True)
class GoldenCase:
    case_id: str
    failure_signature: str
    query: str
    expected_capability: str


@dataclass(frozen=True)
class AgentBuild:
    """Candidate build evaluated offline before ever touching live users."""

    version: str
    supported_capabilities: frozenset[str]


@dataclass(frozen=True)
class OnlineTelemetryRecord:
    """Real-world interaction signal logged in production."""

    session_id: str
    variant: str
    raw_query: str
    turn_count: int
    sentiment_score: float  # [-1.0, 1.0]
    manual_escalation: bool
    thumbs_up: bool | None
    autorater_flagged: bool
    converted: bool
    failure_signature: str = "healthy"
    required_capability: str = "standard_qa"


class OfflineEvaluationGate:
    """Isolated fast/safe development evaluator required before any online deployment."""

    def __init__(self, *, min_pass_rate: float = 0.90) -> None:
        self.min_pass_rate = min_pass_rate

    def evaluate(self, build: AgentBuild, golden_suite: list[GoldenCase]) -> dict[str, Any]:
        if not golden_suite:
            return {"version": build.version, "pass_rate": 1.0, "passed": True, "failing_cases": []}
        failing = [
            c.case_id for c in golden_suite if c.expected_capability not in build.supported_capabilities
        ]
        pass_rate = round((len(golden_suite) - len(failing)) / len(golden_suite), 4)
        return {
            "version": build.version,
            "pass_rate": pass_rate,
            "passed": pass_rate >= self.min_pass_rate,
            "failing_cases": failing,
        }


class QualityFlywheel:
    """Connects Online Failure Capture -> PII-Safe Extraction -> Offline Golden -> Safe Deploy."""

    def __init__(
        self,
        *,
        max_normal_turns: int = 8,
        min_healthy_sentiment: float = -0.1,
    ) -> None:
        self.max_normal_turns = max_normal_turns
        self.min_healthy_sentiment = min_healthy_sentiment

    def require_offline_pass_before_deploy(self, offline_report: dict[str, Any]) -> None:
        """Enforce rule: must pass safe offline evaluation before touching live traffic."""
        if not offline_report.get("passed"):
            raise PermissionError(
                f"Blocked production deploy for '{offline_report.get('version')}': "
                f"offline pass_rate={offline_report.get('pass_rate')} failed gate"
            )

    def capture_online_failures(self, records: list[OnlineTelemetryRecord]) -> list[OnlineTelemetryRecord]:
        """Step 1: Identify live failures via turns, sentiment, escalations, thumbs down, or autorater."""
        flagged: list[OnlineTelemetryRecord] = []
        for rec in records:
            if (
                rec.turn_count > self.max_normal_turns
                or rec.sentiment_score < self.min_healthy_sentiment
                or rec.manual_escalation
                or rec.thumbs_up is False
                or rec.autorater_flagged
            ):
                flagged.append(rec)
        return flagged

    def extract_and_add_to_offline(
        self,
        flagged_records: list[OnlineTelemetryRecord],
        offline_golden: list[GoldenCase],
    ) -> dict[str, Any]:
        """Steps 2-3: Sanitize PII/access concerns and deduplicate emergent failures into golden set."""
        existing_sigs = {case.failure_signature for case in offline_golden}
        added_ids: list[str] = []

        for idx, rec in enumerate(flagged_records, start=1):
            if rec.failure_signature in existing_sigs:
                continue
            sanitized_query = _EMAIL_RE.sub("[REDACTED_EMAIL]", rec.raw_query)
            new_case = GoldenCase(
                case_id=f"flywheel-{len(offline_golden) + idx}",
                failure_signature=rec.failure_signature,
                query=sanitized_query,
                expected_capability=rec.required_capability,
            )
            offline_golden.append(new_case)
            existing_sigs.add(rec.failure_signature)
            added_ids.append(new_case.case_id)

        return {"added_count": len(added_ids), "added_case_ids": added_ids, "golden_size": len(offline_golden)}

    @staticmethod
    def verify_online_ab_rollout(
        *,
        control_records: list[OnlineTelemetryRecord],
        treatment_records: list[OnlineTelemetryRecord],
        min_samples_per_arm: int = 20,
    ) -> dict[str, Any]:
        """Steps 5 (A/B & Shadow guard): Avoid acting on noisy low-volume live feedback."""
        if len(control_records) < min_samples_per_arm or len(treatment_records) < min_samples_per_arm:
            return {
                "status": "collecting_traffic",
                "ready_to_decide": False,
                "control_n": len(control_records),
                "treatment_n": len(treatment_records),
            }

        def _rate(items: list[OnlineTelemetryRecord], pred: Callable[[OnlineTelemetryRecord], bool]) -> float:
            return round(sum(1 for x in items if pred(x)) / len(items), 4)

        ctrl_conv = _rate(control_records, lambda r: r.converted)
        trt_conv = _rate(treatment_records, lambda r: r.converted)
        ctrl_esc = _rate(control_records, lambda r: r.manual_escalation)
        trt_esc = _rate(treatment_records, lambda r: r.manual_escalation)

        improved = trt_conv > ctrl_conv and trt_esc <= ctrl_esc
        return {
            "status": "verified_winner" if improved else "no_lift_or_regression",
            "ready_to_decide": True,
            "conversion_lift": round(trt_conv - ctrl_conv, 4),
            "escalation_delta": round(trt_esc - ctrl_esc, 4),
            "deploy_treatment": improved,
        }
