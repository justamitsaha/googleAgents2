"""Offline models for Cloud Trace instrumentation, spans, traces, sessions, and diagnostics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class Span:
    """Single timed step within an agent turn (e.g., model_call or tool_call)."""

    span_id: str
    kind: Literal["model_call", "tool_call"]
    name: str
    duration_ms: int
    payload: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_dict(
        cls,
        *,
        span_id: str,
        kind: Literal["model_call", "tool_call"],
        name: str,
        duration_ms: int,
        payload: dict[str, str] | None = None,
    ) -> "Span":
        return cls(
            span_id=span_id,
            kind=kind,
            name=name,
            duration_ms=duration_ms,
            payload=tuple(sorted((payload or {}).items())),
        )


@dataclass(frozen=True)
class Trace:
    """Factual, immutable record of one agent invocation (turn) built from ordered spans."""

    trace_id: str
    turn_number: int
    model_input: str
    spans: tuple[Span, ...]
    model_response: str


@dataclass
class Session:
    """Multi-turn conversation grouping ordered immutable Traces."""

    session_id: str
    _traces: list[Trace] = field(default_factory=list)

    def append_trace(self, trace: Trace) -> None:
        self._traces.append(trace)

    @property
    def traces(self) -> tuple[Trace, ...]:
        return tuple(self._traces)


@dataclass(frozen=True)
class TelemetryConfig:
    """One-time agent capture configuration for Console or SDK evaluation."""

    cloud_trace_enabled: bool
    gcs_eval_bucket: str
    sdk_mode: bool = False
    gcp_project: str = ""
    env_vars_configured: bool = False
    gcloud_installed: bool = False

    def validate_prerequisites(self) -> list[str]:
        """Return list of missing prerequisites; empty list means setup is valid."""
        missing: list[str] = []
        if not self.cloud_trace_enabled:
            missing.append("cloud_trace_disabled")
        if not self.gcs_eval_bucket.startswith("gs://") or len(self.gcs_eval_bucket) <= 5:
            missing.append("invalid_or_missing_gcs_bucket")
        if self.sdk_mode:
            if not self.env_vars_configured:
                missing.append("sdk_env_vars_not_configured")
            if not self.gcloud_installed:
                missing.append("gcloud_cli_not_installed")
            if not self.gcp_project.strip():
                missing.append("missing_gcp_project_access")
        return missing


class TelemetryCollector:
    """Records agent behavior only when Cloud Trace instrumentation is enabled."""

    def __init__(self, config: TelemetryConfig) -> None:
        self.config = config
        self._sessions: dict[str, Session] = {}

    def record_turn(
        self,
        *,
        session_id: str,
        model_input: str,
        spans: list[Span],
        model_response: str,
    ) -> Trace | None:
        """Capture turn spans into a Trace; returns None when Cloud Trace is disabled."""
        if not self.config.cloud_trace_enabled:
            return None

        session = self._sessions.setdefault(session_id, Session(session_id=session_id))
        turn_num = len(session.traces) + 1
        trace = Trace(
            trace_id=f"{session_id}_t{turn_num}",
            turn_number=turn_num,
            model_input=model_input,
            spans=tuple(spans),
            model_response=model_response,
        )
        session.append_trace(trace)
        return trace

    def dashboard_counts(self) -> dict[str, int]:
        """Return recorded session and agent invocation (trace) counts."""
        return {
            "sessions": len(self._sessions),
            "invocations": sum(len(s.traces) for s in self._sessions.values()),
        }

    def recorded_sessions(self) -> tuple[Session, ...]:
        """Expose captured sessions consumed by offline eval, clustering, and monitors."""
        return tuple(self._sessions.values())


def grade_trace_tool_call(trace: Trace, expected_tool: str, expected_param: tuple[str, str]) -> bool:
    """Trace-level check: inspect single-invocation tool span and parameter."""
    for span in trace.spans:
        if span.kind == "tool_call" and span.name == expected_tool:
            return expected_param in span.payload
    return False


def grade_session_assumption_recovery(
    session: Session,
    *,
    initial_param: tuple[str, str],
    recovered_param: tuple[str, str],
) -> bool:
    """Session-level check: verify agent shifted from initial assumption to user correction."""
    if len(session.traces) < 2:
        return False
    turn1_payloads = [p for s in session.traces[0].spans if s.kind == "tool_call" for p in s.payload]
    later_payloads = [
        p
        for t in session.traces[1:]
        for s in t.spans
        if s.kind == "tool_call"
        for p in s.payload
    ]
    return initial_param in turn1_payloads and recovered_param in later_payloads


class DownstreamEvalDiagnostics:
    """Reads recorded telemetry and flags zero-score results as telemetry gaps."""

    def __init__(self, collector: TelemetryCollector) -> None:
        self.collector = collector

    def diagnose_readiness(self) -> dict[str, object]:
        counts = self.collector.dashboard_counts()
        prereq_gaps = self.collector.config.validate_prerequisites()
        if counts["invocations"] == 0:
            return {
                "status": "TELEMETRY_GAP",
                "reason": "No recorded traces on Cloud Trace; empty eval is a capture failure, not a pass.",
                "counts": counts,
                "missing_prerequisites": prereq_gaps,
            }
        return {
            "status": "READY",
            "reason": "Recorded traces and sessions available for downstream evaluation.",
            "counts": counts,
            "missing_prerequisites": prereq_gaps,
        }

    def run_downstream_cycle(
        self,
        *,
        expected_tool: str,
        initial_param: tuple[str, str],
        recovered_param: tuple[str, str],
    ) -> dict[str, object]:
        """Consume recorded sessions across trace eval, session eval, clustering, and monitor."""
        sessions = self.collector.recorded_sessions()
        if not sessions:
            return {
                "status": "TELEMETRY_GAP",
                "scored_traces": 0,
                "scored_sessions": 0,
                "issue_clusters": {},
            }

        all_traces = [t for s in sessions for t in s.traces]
        trace_passes = sum(
            1 for t in all_traces if grade_trace_tool_call(t, expected_tool, recovered_param)
        )
        session_recoveries = sum(
            1
            for s in sessions
            if grade_session_assumption_recovery(
                s,
                initial_param=initial_param,
                recovered_param=recovered_param,
            )
        )
        issue_clusters: dict[str, list[str]] = {}
        for t in all_traces:
            if not grade_trace_tool_call(t, expected_tool, recovered_param):
                issue_clusters.setdefault("unrecovered_tool_param", []).append(t.trace_id)

        sampled_monitor_pass_rate = round(session_recoveries / len(sessions), 4)
        return {
            "status": "EVALUATED",
            "scored_traces": len(all_traces),
            "trace_target_matches": trace_passes,
            "scored_sessions": len(sessions),
            "session_recovery_rate": sampled_monitor_pass_rate,
            "issue_clusters": issue_clusters,
        }
