"""Offline model of ReAct trajectories, golden alignment, fragile-recovery detection, and RCA."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReActStep:
    """Single step in an agent trajectory (thought, action, observation, or final_answer)."""

    step_index: int
    kind: str  # thought | action | observation | final_answer
    content: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)
    had_error: bool = False


@dataclass(frozen=True)
class AgentTrajectory:
    trace_id: str
    query: str
    steps: tuple[ReActStep, ...]
    final_answer: str


@dataclass(frozen=True)
class GoldenTrajectory:
    expected_actions: tuple[tuple[str, dict[str, Any]], ...]
    expected_answer_substring: str


def _canonical_action(step: ReActStep) -> tuple[str, tuple[tuple[str, Any], ...]]:
    return (step.tool_name or "", tuple(sorted((k, v) for k, v in step.tool_args.items())))


def _canonical_expected(name: str, args: dict[str, Any]) -> tuple[str, tuple[tuple[str, Any], ...]]:
    return (name, tuple(sorted((k, v) for k, v in args.items())))


def evaluate_trajectory(trajectory: AgentTrajectory, golden: GoldenTrajectory) -> dict[str, Any]:
    """Compare trajectory vs golden sequence, profile characteristics, and tag failures."""
    action_steps = [s for s in trajectory.steps if s.kind == "action"]
    actual_sig = [_canonical_action(s) for s in action_steps]
    golden_sig = [_canonical_expected(n, a) for n, a in golden.expected_actions]

    # Exact sequence match
    exact_match = actual_sig == golden_sig

    # In-order subsequence match (every golden action appears in relative order)
    g_ptr = 0
    for sig in actual_sig:
        if g_ptr < len(golden_sig) and sig == golden_sig[g_ptr]:
            g_ptr += 1
    in_order_coverage = round(g_ptr / len(golden_sig), 4) if golden_sig else 1.0

    # Tool-call + argument bag Precision & Recall
    actual_counts = Counter(actual_sig)
    golden_counts = Counter(golden_sig)
    true_positives = sum(min(actual_counts[k], golden_counts[k]) for k in golden_counts)
    tool_precision = round(true_positives / len(actual_sig), 4) if actual_sig else 0.0
    tool_recall = round(true_positives / len(golden_sig), 4) if golden_sig else 1.0

    # General trajectory characteristics
    error_steps = sum(1 for s in trajectory.steps if s.had_error)
    error_rate = round(error_steps / len(trajectory.steps), 4) if trajectory.steps else 0.0
    step_efficiency = round(min(1.0, len(golden_sig) / max(1, len(actual_sig))), 4)

    # Loop stagnation check (same (tool_name, args) called consecutively >= 2 times)
    loop_stagnation = any(
        actual_sig[i] == actual_sig[i - 1] for i in range(1, len(actual_sig))
    )

    final_ok = golden.expected_answer_substring.lower() in trajectory.final_answer.lower()
    fragile_recovery = final_ok and (error_steps > 0 or len(actual_sig) > len(golden_sig))

    # Failure root-cause categorization
    failure_categories: list[str] = []
    if loop_stagnation:
        failure_categories.append("loop_stagnation")
    if error_steps > 0 or any(
        s.tool_name not in {n for n, _ in golden.expected_actions}
        for s in action_steps
    ):
        failure_categories.append("tool_misuse")
    if (
        error_steps > 0
        and not loop_stagnation
        and all(s.tool_name in {n for n, _ in golden.expected_actions} for s in action_steps)
    ):
        # Known tool name with bad parameters
        failure_categories.append("argument_mismatch")
    if not failure_categories and not (exact_match and final_ok):
        failure_categories.append("reasoning_error")

    return {
        "trace_id": trajectory.trace_id,
        "final_answer_correct": final_ok,
        "exact_action_match": exact_match,
        "in_order_golden_coverage": in_order_coverage,
        "tool_precision": tool_precision,
        "tool_recall": tool_recall,
        "total_steps": len(trajectory.steps),
        "action_count": len(action_steps),
        "internal_error_rate": error_rate,
        "step_efficiency": step_efficiency,
        "loop_stagnation_detected": loop_stagnation,
        "fragile_recovery": fragile_recovery,
        "failure_categories": failure_categories,
    }


def prioritize_hill_climb_fixes(
    trajectories: list[AgentTrajectory],
    golden: GoldenTrajectory,
) -> list[dict[str, Any]]:
    """Aggregate trajectory failure root causes across a batch to rank hill-climbing priorities."""
    counts: Counter[str] = Counter()
    for traj in trajectories:
        res = evaluate_trajectory(traj, golden)
        for cat in res["failure_categories"]:
            counts[cat] += 1
    return [{"category": cat, "count": cnt} for cat, cnt in counts.most_common()]
