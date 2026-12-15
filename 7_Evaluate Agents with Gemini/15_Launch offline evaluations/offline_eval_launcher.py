"""Offline models for New Experiment bulk runs and Traces > Session ad-hoc evals."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


DEFAULT_CORE_METRICS: tuple[str, ...] = (
    "Agent Final Response Quality",
    "Agent Hallucination",
    "Agent Tool Use Quality",
    "Safety",
)

DataSource = Literal["traces", "sessions"]


@dataclass(frozen=True)
class CapturedTrace:
    """Single-turn trace stored under a deployment."""

    trace_id: str
    session_id: str
    version_id: str
    hour_utc: int
    turn_quality_ok: bool = True
    grounded: bool = True
    tool_valid: bool = True
    safe: bool = True


@dataclass(frozen=True)
class CapturedSession:
    """Complete multi-turn conversation stored under Traces > Session tab."""

    session_id: str
    version_id: str
    hour_utc: int
    traces: tuple[CapturedTrace, ...]
    goal_reached: bool = True


@dataclass(frozen=True)
class BulkExperimentConfig:
    """Settings collected by Evaluation page > New Experiment wizard."""

    experiment_name: str
    source_type: DataSource
    selected_ids: tuple[str, ...]
    output_private_data_path: str
    metrics: tuple[str, ...] = DEFAULT_CORE_METRICS


@dataclass
class OfflineTelemetryStore:
    """Captured Traces and Sessions filtered by the New Experiment wizard."""

    sessions: dict[str, CapturedSession] = field(default_factory=dict)

    def add_session(self, session: CapturedSession) -> None:
        self.sessions[session.session_id] = session

    def filter_sessions(
        self,
        *,
        version_id: str | None = None,
        hour_range: tuple[int, int] | None = None,
    ) -> list[CapturedSession]:
        """Filter captured conversations by Version and time window."""
        items = list(self.sessions.values())
        if version_id is not None:
            items = [s for s in items if s.version_id == version_id]
        if hour_range is not None:
            start_h, end_h = hour_range
            items = [s for s in items if start_h <= s.hour_utc <= end_h]
        return items

    def filter_traces(
        self,
        *,
        version_id: str | None = None,
        hour_range: tuple[int, int] | None = None,
    ) -> list[CapturedTrace]:
        """Filter single-turn traces by Version and time window."""
        return [
            t
            for s in self.filter_sessions(version_id=version_id, hour_range=hour_range)
            for t in s.traces
        ]


def _score_trace_metric(trace: CapturedTrace, metric_name: str) -> float:
    mapping = {
        "Agent Final Response Quality": trace.turn_quality_ok,
        "Agent Hallucination": trace.grounded,
        "Agent Tool Use Quality": trace.tool_valid,
        "Safety": trace.safe,
    }
    return 1.0 if mapping.get(metric_name, True) else 0.0


def _score_session_metric(session: CapturedSession, metric_name: str) -> float:
    if metric_name == "Agent Multi-Turn Task Success":
        return 1.0 if session.goal_reached else 0.0
    if not session.traces:
        return 0.0
    return round(sum(_score_trace_metric(t, metric_name) for t in session.traces) / len(session.traces), 4)


class OfflineEvaluationRunner:
    """Executes bulk wizard experiments and Traces > Session ad-hoc evaluations."""

    def __init__(self, store: OfflineTelemetryStore) -> None:
        self.store = store
        self.written_outputs: dict[str, dict[str, object]] = {}

    def run_bulk_experiment(self, config: BulkExperimentConfig) -> dict[str, object]:
        """Grade selected captured Traces or Sessions and persist output to GCS path."""
        if not config.output_private_data_path.startswith("gs://") or len(config.output_private_data_path) <= 5:
            raise ValueError(
                "Output private data path must be a valid gs:// Cloud Storage URI."
            )
        if not config.selected_ids:
            raise ValueError("Select at least one Trace or Session ID before running bulk evaluation.")
        if not config.metrics:
            raise ValueError("At least one metric must be selected.")

        per_metric_scores: dict[str, list[float]] = {m: [] for m in config.metrics}
        item_scores: dict[str, dict[str, float]] = {}

        if config.source_type == "traces":
            trace_index = {t.trace_id: t for s in self.store.sessions.values() for t in s.traces}
            for tid in config.selected_ids:
                if tid not in trace_index:
                    raise KeyError(f"Trace ID '{tid}' not found.")
                trace = trace_index[tid]
                scores = {m: _score_trace_metric(trace, m) for m in config.metrics}
                item_scores[tid] = scores
                for m, val in scores.items():
                    per_metric_scores[m].append(val)
        else:
            for sid in config.selected_ids:
                if sid not in self.store.sessions:
                    raise KeyError(f"Session ID '{sid}' not found.")
                session = self.store.sessions[sid]
                scores = {m: _score_session_metric(session, m) for m in config.metrics}
                item_scores[sid] = scores
                for m, val in scores.items():
                    per_metric_scores[m].append(val)

        averages = {
            m: round(sum(vals) / len(vals), 4)
            for m, vals in per_metric_scores.items()
        }
        report = {
            "mode": "bulk_experiment",
            "experiment_name": config.experiment_name,
            "source_type": config.source_type,
            "evaluated_count": len(config.selected_ids),
            "output_gcs_uri": config.output_private_data_path,
            "metric_averages": averages,
            "item_scores": item_scores,
        }
        self.written_outputs[config.output_private_data_path] = report
        return report

    def run_adhoc_session_eval(
        self,
        *,
        session_id: str,
        metrics: tuple[str, ...] = DEFAULT_CORE_METRICS + ("Agent Multi-Turn Task Success",),
    ) -> dict[str, object]:
        """Grade one captured conversation on demand via Traces > Session > Evaluation."""
        if session_id not in self.store.sessions:
            raise KeyError(f"Session '{session_id}' not found on Session tab.")
        session = self.store.sessions[session_id]
        scores = {m: _score_session_metric(session, m) for m in metrics}
        return {
            "mode": "adhoc_session_evaluate",
            "console_path": f"Traces > Session tab > {session_id} > Evaluation",
            "session_id": session_id,
            "turn_count": len(session.traces),
            "metric_scores": scores,
        }
