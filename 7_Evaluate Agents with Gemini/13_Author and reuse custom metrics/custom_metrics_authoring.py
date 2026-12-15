"""Offline models for authoring, mixing, reusing, and duplicating custom metrics."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, Literal


MetricKind = Literal["custom_llm", "custom_code"]


def recommend_custom_metric_kind(*, verifiable_in_code: bool) -> MetricKind:
    """Choose deterministic Python check when possible; reserve LLM judge for judgment calls."""
    return "custom_code" if verifiable_in_code else "custom_llm"


@dataclass(frozen=True)
class TraceSample:
    """Single evaluated turn holding response text and structured tool result payload."""

    sample_id: str
    user_prompt: str
    agent_reply: str
    tool_output: dict[str, object]


@dataclass(frozen=True)
class CustomLLMMetric:
    """Judge-based metric built from a Sample starter template (instruction + criteria + ladder)."""

    name: str
    instruction: str
    criteria: tuple[str, ...]
    rating_ladder: dict[int, str]
    judge_fn: Callable[[TraceSample, "CustomLLMMetric"], int]
    kind: MetricKind = "custom_llm"

    @classmethod
    def from_sample_template(
        cls,
        *,
        name: str,
        criterion: str,
        instruction: str | None = None,
        judge_fn: Callable[[TraceSample, "CustomLLMMetric"], int] | None = None,
    ) -> "CustomLLMMetric":
        """Generate a starter Custom LLM rubric mimicking the console Sample button."""
        default_ladder = {
            1: "Hostile, defensive, or unprofessional.",
            3: "Neutral and factually adequate.",
            5: "Calm, empathetic, and thoroughly professional.",
        }

        def _default_judge(sample: TraceSample, _metric: "CustomLLMMetric") -> int:
            lower = sample.agent_reply.lower()
            if "calm" in lower or "understand" in lower or "escalat" in lower:
                return 5
            if "fault" in lower or "never" in lower:
                return 1
            return 3

        return cls(
            name=name,
            instruction=instruction or f"Evaluate the response against '{criterion}' using the ladder.",
            criteria=(criterion,),
            rating_ladder=default_ladder,
            judge_fn=judge_fn or _default_judge,
        )

    def score(self, sample: TraceSample) -> dict[str, object]:
        rating = self.judge_fn(sample, self)
        normalized = round((rating - 1) / 4.0, 4)
        return {
            "metric": self.name,
            "kind": self.kind,
            "rating": rating,
            "normalized_score": normalized,
        }


@dataclass(frozen=True)
class CustomCodeMetric:
    """Deterministic Python check metric for objective pass/fail rules."""

    name: str
    description: str
    check_fn: Callable[[TraceSample], bool]
    kind: MetricKind = "custom_code"

    def score(self, sample: TraceSample) -> dict[str, object]:
        passed = bool(self.check_fn(sample))
        return {
            "metric": self.name,
            "kind": self.kind,
            "passed": passed,
            "normalized_score": 1.0 if passed else 0.0,
        }


CustomMetric = CustomLLMMetric | CustomCodeMetric


class ReusableMetricRegistry:
    """Stores custom metrics once for shared offline eval and online monitor execution."""

    def __init__(self) -> None:
        self._metrics: dict[str, CustomMetric] = {}
        self._dependents: dict[str, set[str]] = {}

    def register(self, metric: CustomMetric) -> None:
        if metric.name in self._metrics:
            raise ValueError(f"Metric '{metric.name}' already exists; use duplicate_metric for variants.")
        self._metrics[metric.name] = metric
        self._dependents.setdefault(metric.name, set())

    def attach_target(self, metric_name: str, target_id: str) -> None:
        """Record an offline experiment or online monitor referencing a metric."""
        if metric_name not in self._metrics:
            raise KeyError(f"Metric '{metric_name}' not found in registry.")
        self._dependents[metric_name].add(target_id)

    def update_in_place(self, metric_name: str, **changes: object) -> CustomMetric:
        """Disallow mutating metrics already bound to runs/monitors."""
        if metric_name not in self._metrics:
            raise KeyError(f"Metric '{metric_name}' not found in registry.")
        if self._dependents[metric_name]:
            raise RuntimeError(
                f"Cannot modify '{metric_name}' in place while referenced by {sorted(self._dependents[metric_name])}; "
                "duplicate it as a new variant instead."
            )
        updated = replace(self._metrics[metric_name], **changes)
        self._metrics[metric_name] = updated
        return updated

    def duplicate_metric(self, source_name: str, new_name: str, **edits: object) -> CustomMetric:
        """Create a variant safely without disturbing existing runs or monitors."""
        if source_name not in self._metrics:
            raise KeyError(f"Source metric '{source_name}' not found.")
        if new_name in self._metrics:
            raise ValueError(f"Variant name '{new_name}' already exists.")
        cloned = replace(self._metrics[source_name], name=new_name, **edits)
        self._metrics[new_name] = cloned
        self._dependents[new_name] = set()
        return cloned

    def evaluate(self, target_id: str, metric_names: list[str], sample: TraceSample) -> dict[str, object]:
        """Execute any mix of Custom LLM and Custom code metrics consistently across targets."""
        results: dict[str, object] = {}
        for name in metric_names:
            self.attach_target(name, target_id)
            results[name] = self._metrics[name].score(sample)
        return {
            "target": target_id,
            "sample_id": sample.sample_id,
            "scores": results,
        }
