"""Offline synthesis of Gemini's shared eval engine, entry points, and lifecycles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Literal


EvalMode = Literal["offline", "online"]
Cadence = Literal["ad_hoc", "ci_cd", "scheduled"]


@dataclass(frozen=True)
class SessionSample:
    """Captured, simulated, or sampled live session evaluated by the shared engine."""

    session_id: str
    source: Literal["captured", "simulated", "live_traffic"]
    tool_calls_valid: bool
    answer_helpful: bool


@dataclass(frozen=True)
class EngineResult:
    """Deterministic evaluation report emitted by the single underlying Gemini eval engine."""

    entry_point: str
    mode: EvalMode
    cadence: Cadence
    console_surface: str
    total_sessions: int
    passed_sessions: int
    pass_rate: float
    per_session_passed: tuple[tuple[str, bool], ...]


class UnifiedGeminiEvalEngine:
    """Single underlying evaluation engine shared by Console Wizard and SDK."""

    def evaluate(
        self,
        *,
        entry_point: str,
        mode: EvalMode,
        cadence: Cadence,
        console_surface: str,
        sessions: Iterable[SessionSample],
    ) -> EngineResult:
        """Score a batch of SessionSamples consistently regardless of entry point."""
        items = list(sessions)
        if not items:
            raise ValueError("Cannot run evaluation on an empty session dataset.")

        scored = tuple(
            (s.session_id, s.tool_calls_valid and s.answer_helpful)
            for s in items
        )
        passed = sum(1 for _, ok in scored if ok)
        return EngineResult(
            entry_point=entry_point,
            mode=mode,
            cadence=cadence,
            console_surface=console_surface,
            total_sessions=len(scored),
            passed_sessions=passed,
            pass_rate=round(passed / len(scored), 4),
            per_session_passed=scored,
        )


class ConsoleWizardEntryPoint:
    """Guided UI entry point targeting New experiment wizard and Online monitors."""

    def __init__(self, engine: UnifiedGeminiEvalEngine) -> None:
        self._engine = engine

    def run_new_experiment_wizard(
        self,
        sessions: Iterable[SessionSample],
        *,
        cadence: Literal["ad_hoc", "ci_cd"] = "ad_hoc",
    ) -> EngineResult:
        items = list(sessions)
        if any(s.source == "live_traffic" for s in items):
            raise ValueError("Offline experiment wizard evaluates captured or simulated sessions.")
        return self._engine.evaluate(
            entry_point="console_wizard",
            mode="offline",
            cadence=cadence,
            console_surface="Evaluation > New experiment wizard",
            sessions=items,
        )


class GeminiSDKEntryPoint:
    """Scriptable SDK entry point reaching the same UnifiedGeminiEvalEngine for CI/CD."""

    def __init__(self, engine: UnifiedGeminiEvalEngine, min_ci_pass_rate: float = 0.85) -> None:
        self._engine = engine
        self.min_ci_pass_rate = min_ci_pass_rate

    def run_offline_experiment(self, sessions: Iterable[SessionSample]) -> EngineResult:
        return self._engine.evaluate(
            entry_point="gemini_sdk",
            mode="offline",
            cadence="ad_hoc",
            console_surface="SDK -> Eval Engine",
            sessions=sessions,
        )

    def run_ci_regression_gate(self, sessions: Iterable[SessionSample]) -> tuple[EngineResult, bool]:
        """Run repeatable offline regression checks in CI/CD and return (report, ci_passed)."""
        result = self._engine.evaluate(
            entry_point="gemini_sdk",
            mode="offline",
            cadence="ci_cd",
            console_surface="Evaluation > New experiment wizard (CI/CD)",
            sessions=sessions,
        )
        return result, result.pass_rate >= self.min_ci_pass_rate


class OnlineMonitorScheduler:
    """Scheduled production monitoring on Evaluation Page > Online monitors."""

    def __init__(
        self,
        engine: UnifiedGeminiEvalEngine,
        *,
        min_pass_rate: float = 0.85,
    ) -> None:
        self._engine = engine
        self.min_pass_rate = min_pass_rate
        self.history: list[dict[str, object]] = []

    def run_scheduled_tick(
        self,
        *,
        tick_label: str,
        sampler: Callable[[], Iterable[SessionSample]],
    ) -> dict[str, object]:
        samples = list(sampler())
        if any(s.source != "live_traffic" for s in samples):
            raise ValueError("Online monitoring only scores sampled live production traffic.")

        result = self._engine.evaluate(
            entry_point="online_monitor_job",
            mode="online",
            cadence="scheduled",
            console_surface="Evaluation > Online monitors",
            sessions=samples,
        )
        snapshot = {
            "tick": tick_label,
            "sample_size": result.total_sessions,
            "pass_rate": result.pass_rate,
            "drift_alert": result.pass_rate < self.min_pass_rate,
        }
        self.history.append(snapshot)
        return snapshot


@dataclass(frozen=True)
class LifecyclePlan:
    """Evaluation plan mapping lifecycle stage to mode, entry point, and console surface."""

    stage: str
    mode: EvalMode
    cadence: Cadence
    entry_point: str
    console_surface: str


LIFECYCLE_PLANS: dict[str, LifecyclePlan] = {
    "dev_build": LifecyclePlan(
        stage="dev_build",
        mode="offline",
        cadence="ad_hoc",
        entry_point="Console Wizard",
        console_surface="Evaluation > New experiment wizard",
    ),
    "ci_cd_release": LifecyclePlan(
        stage="ci_cd_release",
        mode="offline",
        cadence="ci_cd",
        entry_point="Gemini Platform SDK",
        console_surface="Evaluation > New experiment wizard (CI/CD)",
    ),
    "production_live": LifecyclePlan(
        stage="production_live",
        mode="online",
        cadence="scheduled",
        entry_point="OnlineMonitorScheduler",
        console_surface="Evaluation > Online monitors",
    ),
}


def recommend_evaluation_plan(stage: str) -> LifecyclePlan:
    """Resolve mode, cadence, entry point, and console location for a lifecycle stage."""
    if stage not in LIFECYCLE_PLANS:
        raise ValueError(f"Unsupported lifecycle stage: {stage}")
    return LIFECYCLE_PLANS[stage]


COURSE_STAGE_MAP: tuple[dict[str, str], ...] = (
    {"stage": "1_orient", "focus": "Core terminology, console tour, lifecycle map", "surface": "Overview"},
    {"stage": "2_prepare_cases_metrics", "focus": "Author EvalCases and reusable Metrics", "surface": "Metrics tab"},
    {"stage": "3_offline_evaluation", "focus": "Ad-hoc & CI/CD experiments on traces/sims", "surface": "New experiment wizard"},
    {"stage": "4_online_monitoring", "focus": "Scheduled live production traffic scoring", "surface": "Online monitors tab"},
    {"stage": "5_optimize", "focus": "Fix issue clusters in ADK & re-evaluate", "surface": "ADK + Experiments tab"},
)
