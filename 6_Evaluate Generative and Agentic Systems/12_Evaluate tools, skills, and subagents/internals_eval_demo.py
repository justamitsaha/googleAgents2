"""Offline demo tracing wrong refund root causes across Tool, Skill, and Subagent layers."""

from __future__ import annotations

import json

from agent_internals_eval import (
    ComponentSpec,
    EndToEndTrace,
    RootCauseDiagnosticRunner,
    SkillSpan,
    SubagentSpan,
    ToolSpan,
)


def run_demo() -> dict[str, object]:
    """Isolate tool, skill, and subagent faults and verify clean hill-climb recovery."""
    spec = ComponentSpec(
        expected_subagent="refund_specialist_agent",
        expected_subtask_keys=("refund_amount", "status"),
        expected_skill_name="customer_order_retrieval",
        required_skill_steps=("search_order_db", "check_order_status", "summarize_refund"),
        expected_tool_name="order_lookup_api",
        required_tool_inputs={"customer_id": str},
        required_tool_outputs={"order_ids": list, "order_total": float},
        expected_refund_amount=85.0,
    )
    runner = RootCauseDiagnosticRunner()

    # 1. Fault at Tool layer (wrong output type / missing order_total)
    trace_tool_fault = EndToEndTrace(
        trace_id="trace-tool-bug",
        reported_refund_amount=0.0,
        subagent_span=SubagentSpan("support_root", "refund_specialist_agent", "Process refund", {"refund_amount": 0.0, "status": "error"}, 80.0, 0.002),
        skill_span=SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "Missing total", 120.0, 0.004),
        tool_span=ToolSpan("order_lookup_api", {"customer_id": "cust-1"}, {"order_ids": ["ord-99"]}, 35.0, 0.0005),
    )

    # 2. Fault at Skill layer (skipped "check_order_status" -> returned $100 instead of $85 restocked)
    trace_skill_fault = EndToEndTrace(
        trace_id="trace-skill-bug",
        reported_refund_amount=100.0,
        subagent_span=SubagentSpan("support_root", "refund_specialist_agent", "Process refund", {"refund_amount": 100.0, "status": "ok"}, 85.0, 0.002),
        skill_span=SkillSpan("customer_order_retrieval", ("search_order_db", "summarize_refund"), "Refund $100", 110.0, 0.003),
        tool_span=ToolSpan("order_lookup_api", {"customer_id": "cust-1"}, {"order_ids": ["ord-99"], "order_total": 100.0}, 30.0, 0.0005),
    )

    # 3. Fault at Subagent layer (misrouted to shipping_faq_agent)
    trace_subagent_fault = EndToEndTrace(
        trace_id="trace-subagent-bug",
        reported_refund_amount=None,
        subagent_span=SubagentSpan("support_root", "shipping_faq_agent", "Handle refund", {"answer": "See FAQ"}, 90.0, 0.002),
        skill_span=SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "Order checked", 100.0, 0.003),
        tool_span=ToolSpan("order_lookup_api", {"customer_id": "cust-1"}, {"order_ids": ["ord-99"], "order_total": 100.0}, 30.0, 0.0005),
    )

    # 4. Fixed trace after hill-climbing the Skill prompt
    trace_fixed = EndToEndTrace(
        trace_id="trace-fixed",
        reported_refund_amount=85.0,
        subagent_span=SubagentSpan("support_root", "refund_specialist_agent", "Process refund", {"refund_amount": 85.0, "status": "ok"}, 80.0, 0.002),
        skill_span=SkillSpan("customer_order_retrieval", ("search_order_db", "check_order_status", "summarize_refund"), "Refund $85 after 15% restocking check.", 105.0, 0.003),
        tool_span=ToolSpan("order_lookup_api", {"customer_id": "cust-1"}, {"order_ids": ["ord-99"], "order_total": 100.0}, 30.0, 0.0005),
    )

    d_tool = runner.diagnose(trace_tool_fault, spec)
    d_skill = runner.diagnose(trace_skill_fault, spec)
    d_sub = runner.diagnose(trace_subagent_fault, spec)
    d_fixed = runner.diagnose(trace_fixed, spec)
    hill_gain = runner.compare_hill_climb(baseline_diag=d_skill, improved_diag=d_fixed)

    return {
        "tool_bug_fault_layer": d_tool["fault_layer"],
        "skill_bug_fault_layer": d_skill["fault_layer"],
        "subagent_bug_fault_layer": d_sub["fault_layer"],
        "fixed_end_to_end_passed": d_fixed["end_to_end_passed"],
        "fixed_latency_attribution_pct": {
            k: v["latency_pct"] for k, v in d_fixed["component_attribution"].items()
        },
        "hill_climb_vs_skill_bug": hill_gain,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
