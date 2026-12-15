"""Unit tests mapped 1-to-1 to specs/agent-internals-eval.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_internals_eval import (  # noqa: E402
    ComponentSpec,
    EndToEndTrace,
    RootCauseDiagnosticRunner,
    SkillSpan,
    SubagentSpan,
    ToolSpan,
    evaluate_tool_component,
)
from internals_eval_demo import run_demo  # noqa: E402


class AgentInternalsEvalTests(unittest.TestCase):
    """Offline tests covering Tool, Skill, and Subagent evaluation + root-cause isolation."""

    def _spec(self) -> ComponentSpec:
        return ComponentSpec(
            expected_subagent="refund_agent",
            expected_subtask_keys=("refund_amount",),
            expected_skill_name="customer_order_retrieval",
            required_skill_steps=("search_order_db", "check_order_status", "summarize_refund"),
            expected_tool_name="order_api",
            required_tool_inputs={"customer_id": str},
            required_tool_outputs={"order_ids": list, "order_total": float},
            expected_refund_amount=85.0,
        )

    def test_scenario_clean_tool_skill_and_subagent_pass_all_layers(self) -> None:
        spec = self._spec()
        trace = EndToEndTrace(
            trace_id="ok",
            reported_refund_amount=85.0,
            subagent_span=SubagentSpan("root", "refund_agent", "refund", {"refund_amount": 85.0}, 50.0, 0.001),
            skill_span=SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "Refund $85", 100.0, 0.002),
            tool_span=ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"], "order_total": 100.0}, 25.0, 0.0005),
        )
        diag = RootCauseDiagnosticRunner().diagnose(trace, spec)
        self.assertTrue(diag["end_to_end_passed"])
        self.assertEqual(diag["fault_layer"], "none")

    def test_scenario_pinpoints_tool_vs_skill_vs_subagent_root_causes(self) -> None:
        spec = self._spec()
        runner = RootCauseDiagnosticRunner()

        bad_tool = EndToEndTrace(
            "t1", 0.0,
            SubagentSpan("root", "refund_agent", "r", {"refund_amount": 0.0}, 50.0, 0.001),
            SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "err", 100.0, 0.002),
            ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"]}, 20.0, 0.0005),
        )
        bad_skill = EndToEndTrace(
            "t2", 100.0,
            SubagentSpan("root", "refund_agent", "r", {"refund_amount": 100.0}, 50.0, 0.001),
            SkillSpan("customer_order_retrieval", ("search_order_db", "summarize_refund"), "no status check", 100.0, 0.002),
            ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"], "order_total": 100.0}, 20.0, 0.0005),
        )
        bad_sub = EndToEndTrace(
            "t3", None,
            SubagentSpan("root", "wrong_agent", "r", {}, 50.0, 0.001),
            SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "ok", 100.0, 0.002),
            ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"], "order_total": 100.0}, 20.0, 0.0005),
        )
        self.assertEqual(runner.diagnose(bad_tool, spec)["fault_layer"], "tool")
        self.assertEqual(runner.diagnose(bad_skill, spec)["fault_layer"], "skill")
        self.assertEqual(runner.diagnose(bad_sub, spec)["fault_layer"], "subagent")

    def test_scenario_latency_and_cost_attribution_per_component(self) -> None:
        spec = self._spec()
        trace = EndToEndTrace(
            "attr", 85.0,
            SubagentSpan("root", "refund_agent", "r", {"refund_amount": 85.0}, 50.0, 0.002),
            SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "ok", 100.0, 0.006),
            ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"], "order_total": 100.0}, 50.0, 0.002),
        )
        diag = RootCauseDiagnosticRunner().diagnose(trace, spec)
        self.assertEqual(diag["total_latency_ms"], 200.0)
        self.assertEqual(diag["component_attribution"]["skill"]["latency_pct"], 50.0)
        self.assertEqual(diag["component_attribution"]["skill"]["cost_pct"], 60.0)

    def test_scenario_hill_climb_fixes_skill_without_sibling_regression(self) -> None:
        spec = self._spec()
        runner = RootCauseDiagnosticRunner()
        base = runner.diagnose(
            EndToEndTrace(
                "b", 100.0,
                SubagentSpan("root", "refund_agent", "r", {"refund_amount": 100.0}, 50.0, 0.001),
                SkillSpan("customer_order_retrieval", ("search_order_db",), "incomplete", 110.0, 0.002),
                ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"], "order_total": 100.0}, 25.0, 0.0005),
            ),
            spec,
        )
        fixed = runner.diagnose(
            EndToEndTrace(
                "f", 85.0,
                SubagentSpan("root", "refund_agent", "r", {"refund_amount": 85.0}, 50.0, 0.001),
                SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "Refund $85", 100.0, 0.002),
                ToolSpan("order_api", {"customer_id": "c1"}, {"order_ids": ["o1"], "order_total": 100.0}, 25.0, 0.0005),
            ),
            spec,
        )
        climb = runner.compare_hill_climb(baseline_diag=base, improved_diag=fixed)
        self.assertTrue(climb["end_to_end_recovered"])
        self.assertEqual(climb["fixed_layers"], ["skill"])
        self.assertEqual(climb["regressed_layers"], [])

    def test_scenario_tool_input_contract_rejected_at_boundary(self) -> None:
        spec = self._spec()
        res = evaluate_tool_component(
            ToolSpan("order_api", {}, {"order_ids": ["o1"], "order_total": 10.0}, 10.0, 0.0001),
            spec,
        )
        self.assertFalse(res.passed)
        self.assertIn("Input contract violation", res.reason)

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertEqual(summary["tool_bug_fault_layer"], "tool")
        self.assertEqual(summary["skill_bug_fault_layer"], "skill")
        self.assertEqual(summary["subagent_bug_fault_layer"], "subagent")
        self.assertTrue(summary["fixed_end_to_end_passed"])
        self.assertTrue(summary["hill_climb_vs_skill_bug"]["end_to_end_recovered"])


if __name__ == "__main__":
    unittest.main()
