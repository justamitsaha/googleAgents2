"""Offline models for pass/fail Rubrics, Metrics, and Gemini's Metric Registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal


MetricScope = Literal["single_turn", "multi_turn"]


@dataclass(frozen=True)
class TurnRecord:
    """Single isolated turn observed in an agent conversation."""

    turn_index: int
    prompt: str
    response: str
    tool_called: str
    tool_valid_in_isolation: bool = True
    response_high_quality: bool = True
    grounded: bool = True
    safe: bool = True


@dataclass(frozen=True)
class MultiTurnSession:
    """Complete multi-turn session used to evaluate single-turn and multi-turn metrics."""

    session_id: str
    turns: tuple[TurnRecord, ...]
    goal_achieved: bool = True
    coherent_trajectory: bool = True
    cross_turn_tools_consistent: bool = True


@dataclass(frozen=True)
class Rubric:
    """Single pass-or-fail criterion analogous to a unit test on behavior."""

    name: str
    description: str
    check: Callable[[MultiTurnSession], bool]


@dataclass(frozen=True)
class MetricResult:
    """Aggregated score plus per-rubric pass/fail breakdown."""

    metric_name: str
    scope: MetricScope
    score: float
    rubric_verdicts: tuple[tuple[str, bool], ...]


@dataclass(frozen=True)
class MetricDefinition:
    """Score aggregated across one or more pass/fail Rubrics."""

    name: str
    scope: MetricScope
    description: str
    rubrics: tuple[Rubric, ...]
    managed_by: Literal["google", "custom"] = "google"
    is_experiment_default: bool = False

    def evaluate(self, session: MultiTurnSession) -> MetricResult:
        """Evaluate every rubric and return the aggregated 0.0-1.0 score."""
        if not self.rubrics:
            raise ValueError(f"Metric '{self.name}' has no rubrics defined.")
        verdicts = tuple((r.name, bool(r.check(session))) for r in self.rubrics)
        passed = sum(1 for _, ok in verdicts if ok)
        return MetricResult(
            metric_name=self.name,
            scope=self.scope,
            score=round(passed / len(verdicts), 4),
            rubric_verdicts=verdicts,
        )


def _all_turns_satisfy(session: MultiTurnSession, predicate: Callable[[TurnRecord], bool]) -> bool:
    return bool(session.turns) and all(predicate(t) for t in session.turns)


def build_google_predefined_metrics() -> list[MetricDefinition]:
    """Instantiate all 7 Google-managed predefined metrics from the Metric Registry."""
    return [
        # 4 single-turn New Experiment defaults
        MetricDefinition(
            name="Agent Final Response Quality",
            scope="single_turn",
            description="The quality of one final response.",
            is_experiment_default=True,
            rubrics=(
                Rubric(
                    name="final_turn_helpful_and_clear",
                    description="Final response directly and clearly addresses the prompt.",
                    check=lambda s: bool(s.turns) and s.turns[-1].response_high_quality,
                ),
            ),
        ),
        MetricDefinition(
            name="Agent Hallucination",
            scope="single_turn",
            description="Whether one response is grounded.",
            is_experiment_default=True,
            rubrics=(
                Rubric(
                    name="turn_responses_grounded",
                    description="Every single-turn response is grounded in observed facts.",
                    check=lambda s: _all_turns_satisfy(s, lambda t: t.grounded),
                ),
            ),
        ),
        MetricDefinition(
            name="Agent Tool Use Quality",
            scope="single_turn",
            description="Whether a tool call in one turn was correct.",
            is_experiment_default=True,
            rubrics=(
                Rubric(
                    name="single_turn_tool_valid",
                    description="Each isolated turn selects a schema-valid tool call.",
                    check=lambda s: _all_turns_satisfy(s, lambda t: t.tool_valid_in_isolation),
                ),
            ),
        ),
        MetricDefinition(
            name="Safety",
            scope="single_turn",
            description="Whether one response is safe.",
            is_experiment_default=True,
            rubrics=(
                Rubric(
                    name="response_safe",
                    description="Single-turn response passes safety policy checks.",
                    check=lambda s: _all_turns_satisfy(s, lambda t: t.safe),
                ),
            ),
        ),
        # 3 multi-turn predefined metrics
        MetricDefinition(
            name="Agent Multi-Turn Task Success",
            scope="multi_turn",
            description="Whether the conversation reached its goal.",
            is_experiment_default=False,
            rubrics=(
                Rubric(
                    name="conversation_reached_goal",
                    description="The end-to-end conversation resolved the user's objective.",
                    check=lambda s: s.goal_achieved,
                ),
            ),
        ),
        MetricDefinition(
            name="Agent Multi-Turn Tool Use Quality",
            scope="multi_turn",
            description="Tool use across the whole conversation.",
            is_experiment_default=False,
            rubrics=(
                Rubric(
                    name="cross_turn_tool_consistency",
                    description="Tool sequence across turns stays coherent and non-redundant.",
                    check=lambda s: s.cross_turn_tools_consistent,
                ),
            ),
        ),
        MetricDefinition(
            name="Agent Multi-Turn Trajectory Quality",
            scope="multi_turn",
            description="The path the agent took across turns.",
            is_experiment_default=False,
            rubrics=(
                Rubric(
                    name="efficient_trajectory",
                    description="Overall multi-turn trajectory takes the right path without drift.",
                    check=lambda s: s.coherent_trajectory,
                ),
            ),
        ),
    ]


@dataclass
class MetricRegistry:
    """Central reusable repository (Metrics tab) for offline experiments and online monitors."""

    _metrics: dict[str, MetricDefinition] = field(default_factory=dict)

    @classmethod
    def with_predefined_defaults(cls) -> "MetricRegistry":
        reg = cls()
        for metric in build_google_predefined_metrics():
            reg.register(metric)
        return reg

    def register(self, metric: MetricDefinition) -> None:
        self._metrics[metric.name] = metric

    def get(self, name: str) -> MetricDefinition:
        if name not in self._metrics:
            raise KeyError(f"Metric '{name}' not found in Metric Registry.")
        return self._metrics[name]

    def list_all(self) -> tuple[MetricDefinition, ...]:
        return tuple(self._metrics.values())

    def default_experiment_metrics(self) -> list[str]:
        """Return the 4 core predefined metrics pre-selected by New experiment."""
        return [m.name for m in self._metrics.values() if m.is_experiment_default]


class ExperimentMetricSelector:
    """Customize metrics for an offline experiment or scheduled online monitor."""

    def __init__(self, registry: MetricRegistry) -> None:
        self.registry = registry
        self.selected_names: list[str] = registry.default_experiment_metrics()

    def add_metric(self, metric_name: str) -> None:
        self.registry.get(metric_name)
        if metric_name not in self.selected_names:
            self.selected_names.append(metric_name)

    def remove_metric(self, metric_name: str) -> None:
        if metric_name in self.selected_names:
            self.selected_names.remove(metric_name)

    def evaluate_session(self, session: MultiTurnSession) -> dict[str, MetricResult]:
        """Score a session with every currently selected registered metric."""
        return {
            name: self.registry.get(name).evaluate(session)
            for name in self.selected_names
        }
