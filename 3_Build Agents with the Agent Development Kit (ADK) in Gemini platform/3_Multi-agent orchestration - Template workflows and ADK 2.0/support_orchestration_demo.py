"""Demonstrates template loops, ADK 2.0 fan-out/JoinNode graphs, and single_turn delegation."""

from __future__ import annotations

import json
from typing import Any

from orchestration_engine import (
    CoordinatorRunner,
    Event,
    JoinNode,
    LoopAgent,
    SimpleAgent,
    Workflow,
    exit_loop,
)


def run_orchestration_demo() -> dict[str, Any]:
    # 1. Template LoopAgent with max_iterations safety ceiling + exit_loop()
    def draft_fn(prompt: str, state: dict[str, Any]) -> str:
        attempt = state.get("attempt", 0) + 1
        state["attempt"] = attempt
        return f"{prompt} (draft v{attempt})"

    def quality_fn(draft: str, state: dict[str, Any]) -> str:
        if state.get("attempt", 0) >= 2:
            exit_loop()
        return draft

    refine_loop = LoopAgent(
        name="response_refiner",
        sub_agents=[SimpleAgent("draft_agent", draft_fn), SimpleAgent("quality_agent", quality_fn)],
        max_iterations=5,
    )
    loop_res = refine_loop.run("Customer refund explanation")

    # 2. ADK 2.0 Graph Workflow: fan-out -> JoinNode -> synthesizer
    billing = SimpleAgent("billing_agent", lambda msg, _s: {"charge_usd": 89.0, "topic": msg})
    shipping = SimpleAgent("shipping_agent", lambda msg, _s: {"eta": "delayed_2_days", "topic": msg})
    returns = SimpleAgent("returns_agent", lambda msg, _s: {"eligible": True, "topic": msg})
    join = JoinNode(name="join")
    synthesizer = SimpleAgent(
        "synthesizer",
        lambda merged, _s: f"Merged {sorted(merged.keys())}: charge={merged['billing_agent']['charge_usd']}, eta={merged['shipping_agent']['eta']}",
    )

    def router(label: str) -> Any:
        if label == "MULTI":
            return "dispatch_all"  # Plain value triggers parallel fan-out!
        return Event(payload=label, route=label)

    multi_graph = Workflow(
        name="multi_category_workflow",
        edges=[
            ("START", lambda msg: "MULTI" if "charge" in msg and "arrived" in msg else "BILLING", router),
            (router, billing),
            (router, shipping),
            (router, returns),
            (billing, join),
            (shipping, join),
            (returns, join),
            (join, synthesizer),
        ],
    )
    graph_res = multi_graph.run("Why was I charged when my order hasn't arrived?")

    # 3. Coordinator Task-Based Collaboration (parallel single_turn specialists)
    coord = CoordinatorRunner(
        "support_coordinator",
        sub_agents=[
            SimpleAgent("billing_agent", lambda t, _s: {"balance_due": 0, "charged": 89.0, "q": t}, mode="single_turn"),
            SimpleAgent("shipping_agent", lambda t, _s: {"status": "IN_TRANSIT", "q": t}, mode="single_turn"),
        ],
    )
    coord_res = coord.delegate_turn(
        [
            {"tool": "request_task_billing_agent", "task": "Check charge for order #42"},
            {"tool": "request_task_shipping_agent", "task": "Track delivery for order #42"},
        ]
    )

    return {
        "loop_iterations": loop_res["iterations"],
        "loop_exited_early": loop_res["exited_early"],
        "graph_output": graph_res["output"],
        "coordinator_tools": coord.generated_tools,
        "coordinator_ran_parallel": coord_res["executed_in_parallel"],
        "coordinator_results": coord_res["coordinator_results"],
    }


if __name__ == "__main__":
    print(json.dumps(run_orchestration_demo(), indent=2))
