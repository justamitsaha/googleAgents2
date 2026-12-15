"""Offline component-level evaluation for Tools, Skills, and Subagents during hill climbing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class ToolSpan:
    """Programmatic tool execution with fixed inputs, outputs, latency, and cost."""

    tool_name: str
    inputs: dict[str, Any]
    outputs: dict[str, Any]
    latency_ms: float
    cost_usd: float
    error: str | None = None


@dataclass(frozen=True)
class SkillSpan:
    """Guided model capability orchestrating reasoning steps and optional tool usage."""

    skill_name: str
    executed_steps: tuple[str, ...]
    summary_text: str
    latency_ms: float
    cost_usd: float


@dataclass(frozen=True)
class SubagentSpan:
    """Specialized child agent invoked by a parent orchestrator."""

    parent_agent: str
    delegated_subagent: str
    subtask_goal: str
    returned_result: dict[str, Any]
    latency_ms: float
    cost_usd: float


@dataclass(frozen=True)
class ComponentSpec:
    """Expected contract definitions for Tool, Skill, and Subagent verification."""

    expected_subagent: str
    expected_subtask_keys: tuple[str, ...]
    expected_skill_name: str
    required_skill_steps: tuple[str, ...]
    expected_tool_name: str
    required_tool_inputs: dict[str, type]
    required_tool_outputs: dict[str, type]
    expected_refund_amount: float


@dataclass(frozen=True)
class EndToEndTrace:
    """Complete execution trace tying subagent delegation, skill steps, and tool calls."""

    trace_id: str
    reported_refund_amount: float | None
    subagent_span: SubagentSpan
    skill_span: SkillSpan
    tool_span: ToolSpan


@dataclass(frozen=True)
class ComponentEvalResult:
    layer: str  # tool | skill | subagent
    passed: bool
    reason: str
    latency_ms: float
    cost_usd: float


def _check_typed_fields(data: dict[str, Any], rules: dict[str, type]) -> str | None:
    for key, expected_t in rules.items():
        if key not in data:
            return f"Missing key '{key}'"
        val = data[key]
        if expected_t is bool:
            if not isinstance(val, bool):
                return f"Key '{key}' expected bool"
        elif expected_t in (float, int):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                return f"Key '{key}' expected numeric {expected_t.__name__}"
        elif not isinstance(val, expected_t):
            return f"Key '{key}' expected {expected_t.__name__}"
    return None


def evaluate_tool_component(span: ToolSpan, spec: ComponentSpec) -> ComponentEvalResult:
    """Verify programmatic Tool fixed input/output contract and runtime health."""
    if span.tool_name != spec.expected_tool_name:
        return ComponentEvalResult("tool", False, f"Wrong tool '{span.tool_name}'", span.latency_ms, span.cost_usd)
    if span.error:
        return ComponentEvalResult("tool", False, f"Tool runtime error: {span.error}", span.latency_ms, span.cost_usd)
    in_err = _check_typed_fields(span.inputs, spec.required_tool_inputs)
    if in_err:
        return ComponentEvalResult("tool", False, f"Input contract violation: {in_err}", span.latency_ms, span.cost_usd)
    out_err = _check_typed_fields(span.outputs, spec.required_tool_outputs)
    if out_err:
        return ComponentEvalResult("tool", False, f"Output contract violation: {out_err}", span.latency_ms, span.cost_usd)
    return ComponentEvalResult("tool", True, "Tool I/O contract satisfied", span.latency_ms, span.cost_usd)


def evaluate_skill_component(span: SkillSpan, spec: ComponentSpec) -> ComponentEvalResult:
    """Verify Skill guided reasoning followed required step sequence and produced summary."""
    if span.skill_name != spec.expected_skill_name:
        return ComponentEvalResult("skill", False, f"Wrong skill '{span.skill_name}'", span.latency_ms, span.cost_usd)

    missing = [step for step in spec.required_skill_steps if step not in span.executed_steps]
    if missing:
        return ComponentEvalResult(
            "skill",
            False,
            f"Skipped required reasoning steps: {missing}",
            span.latency_ms,
            span.cost_usd,
        )
    if not span.summary_text.strip():
        return ComponentEvalResult("skill", False, "Skill omitted required summary text", span.latency_ms, span.cost_usd)
    return ComponentEvalResult("skill", True, "Skill workflow steps & summary valid", span.latency_ms, span.cost_usd)


def evaluate_subagent_component(span: SubagentSpan, spec: ComponentSpec) -> ComponentEvalResult:
    """Verify parent agent handed off cleanly to specialized Subagent and returned required keys."""
    if span.delegated_subagent != spec.expected_subagent:
        return ComponentEvalResult(
            "subagent",
            False,
            f"Misrouted delegation to '{span.delegated_subagent}' (expected '{spec.expected_subagent}')",
            span.latency_ms,
            span.cost_usd,
        )
    missing_keys = [k for k in spec.expected_subtask_keys if k not in span.returned_result]
    if missing_keys:
        return ComponentEvalResult(
            "subagent",
            False,
            f"Subagent output missing required keys: {missing_keys}",
            span.latency_ms,
            span.cost_usd,
        )
    return ComponentEvalResult("subagent", True, "Subagent delegation & subtask completed", span.latency_ms, span.cost_usd)


class RootCauseDiagnosticRunner:
    """Isolates failures across Subagent -> Skill -> Tool layers and attributes cost/latency."""

    def diagnose(self, trace: EndToEndTrace, spec: ComponentSpec) -> dict[str, Any]:
        sub_res = evaluate_subagent_component(trace.subagent_span, spec)
        skill_res = evaluate_skill_component(trace.skill_span, spec)
        tool_res = evaluate_tool_component(trace.tool_span, spec)

        end_to_end_ok = (
            trace.reported_refund_amount is not None
            and abs(trace.reported_refund_amount - spec.expected_refund_amount) < 1e-6
            and sub_res.passed
            and skill_res.passed
            and tool_res.passed
        )

        # Attribute root-cause priority: check delegation, then tool contract, then skill reasoning
        if not sub_res.passed:
            fault_layer = "subagent"
            fault_reason = sub_res.reason
        elif not tool_res.passed:
            fault_layer = "tool"
            fault_reason = tool_res.reason
        elif not skill_res.passed:
            fault_layer = "skill"
            fault_reason = skill_res.reason
        elif not end_to_end_ok:
            fault_layer = "synthesis"
            fault_reason = (
                f"Refund mismatch: got {trace.reported_refund_amount}, expected {spec.expected_refund_amount}"
            )
        else:
            fault_layer = "none"
            fault_reason = "All internal components and final output passed"

        total_latency = round(sub_res.latency_ms + skill_res.latency_ms + tool_res.latency_ms, 2)
        total_cost = round(sub_res.cost_usd + skill_res.cost_usd + tool_res.cost_usd, 6)
        attribution = {
            layer: {
                "latency_ms": r.latency_ms,
                "latency_pct": round((r.latency_ms / max(total_latency, 1e-9)) * 100.0, 1),
                "cost_usd": r.cost_usd,
                "cost_pct": round((r.cost_usd / max(total_cost, 1e-9)) * 100.0, 1),
                "passed": r.passed,
            }
            for layer, r in (("subagent", sub_res), ("skill", skill_res), ("tool", tool_res))
        }

        return {
            "trace_id": trace.trace_id,
            "end_to_end_passed": end_to_end_ok,
            "fault_layer": fault_layer,
            "fault_reason": fault_reason,
            "total_latency_ms": total_latency,
            "total_cost_usd": total_cost,
            "component_attribution": attribution,
        }

    def compare_hill_climb(
        self,
        *,
        baseline_diag: dict[str, Any],
        improved_diag: dict[str, Any],
    ) -> dict[str, Any]:
        """Verify component-level fix yields positive end-to-end gain without sibling regressions."""
        regressions: list[str] = []
        fixed_layers: list[str] = []
        for layer in ("subagent", "skill", "tool"):
            b_ok = baseline_diag["component_attribution"][layer]["passed"]
            i_ok = improved_diag["component_attribution"][layer]["passed"]
            if b_ok and not i_ok:
                regressions.append(layer)
            elif not b_ok and i_ok:
                fixed_layers.append(layer)

        return {
            "fixed_layers": fixed_layers,
            "regressed_layers": regressions,
            "end_to_end_recovered": (
                not baseline_diag["end_to_end_passed"]
                and improved_diag["end_to_end_passed"]
                and not regressions
            ),
            "latency_delta_ms": round(
                improved_diag["total_latency_ms"] - baseline_diag["total_latency_ms"], 2
            ),
        }
