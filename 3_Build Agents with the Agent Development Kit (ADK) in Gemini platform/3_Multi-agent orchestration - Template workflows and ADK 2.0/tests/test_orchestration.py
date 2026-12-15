"""Unit tests mapped to specs/multi-agent-orchestration.md."""

from __future__ import annotations

import unittest

from orchestration_engine import (
    CoordinatorRunner,
    Event,
    JoinNode,
    LoopAgent,
    ParallelAgent,
    SequentialAgent,
    SimpleAgent,
    Workflow,
    exit_loop,
)
from support_orchestration_demo import run_orchestration_demo


class MultiAgentOrchestrationTests(unittest.TestCase):
    """Validates template workflow agents, ADK 2.0 Workflow graphs, and task collaboration."""

    def test_scenario_template_sequential_parallel_and_loop_agents(self) -> None:
        seq = SequentialAgent(
            "order_pipeline",
            [
                SimpleAgent("validate", lambda x, s: f"{x}->validated", output_key="v"),
                SimpleAgent("price", lambda x, s: f"{s['v']}->priced", output_key="p"),
            ],
        )
        seq_res = seq.run("order-1")
        self.assertEqual(seq_res["last_output"], "order-1->validated->priced")

        par = ParallelAgent(
            "account_lookup",
            [
                SimpleAgent("inv", lambda _x, _s: "in_stock", output_key="inv_res"),
                SimpleAgent("promo", lambda _x, _s: "10pct_off", output_key="promo_res"),
            ],
        )
        par_res = par.run("ACC-100")
        self.assertEqual(par_res["state"]["inv_res"], "in_stock")
        self.assertEqual(par_res["state"]["promo_res"], "10pct_off")

        never_stops = LoopAgent(
            "bounded",
            [SimpleAgent("step", lambda x, _s: x + 1)],
            max_iterations=3,
        )
        bounded_res = never_stops.run(0)
        self.assertEqual(bounded_res["iterations"], 3)
        self.assertFalse(bounded_res["exited_early"])

        early = LoopAgent(
            "early_exit",
            [SimpleAgent("check", lambda x, _s: exit_loop())],
            max_iterations=5,
        )
        early_res = early.run(0)
        self.assertTrue(early_res["exited_early"])
        self.assertEqual(early_res["iterations"], 1)

    def test_scenario_adk2_conditional_routing_via_event_route(self) -> None:
        called: list[str] = []

        def mk_agent(label: str) -> SimpleAgent:
            return SimpleAgent(label, lambda x, _s: called.append(label) or f"handled:{label}:{x}")

        wf_router = lambda cat: Event(payload=cat, route=cat)
        wf = Workflow(
            name="support_workflow",
            edges=[
                ("START", lambda msg: "BILLING" if "invoice" in msg else "RETURNS", wf_router),
                (
                    wf_router,
                    {
                        "BILLING": mk_agent("billing_agent"),
                        "SHIPPING": mk_agent("shipping_agent"),
                        "RETURNS": mk_agent("returns_agent"),
                    },
                ),
            ],
        )
        out = wf.run("Check my invoice")
        self.assertEqual(called, ["billing_agent"])
        self.assertEqual(out["output"], "handled:billing_agent:BILLING")

    def test_scenario_adk2_parallel_fanout_and_join_node(self) -> None:
        join = JoinNode("join")
        b = SimpleAgent("billing_agent", lambda x, _s: f"B({x})")
        s = SimpleAgent("shipping_agent", lambda x, _s: f"S({x})")
        r = SimpleAgent("returns_agent", lambda x, _s: f"R({x})")
        syn = SimpleAgent("synthesizer", lambda merged, _s: "|".join(sorted(merged.values())))
        router = lambda x: x

        wf = Workflow(
            name="multi_category_workflow",
            edges=[
                ("START", lambda msg: msg, router),
                (router, b),
                (router, s),
                (router, r),
                (b, join),
                (s, join),
                (r, join),
                (join, syn),
            ],
        )
        res = wf.run("case-9")
        self.assertEqual(res["output"], "B(case-9)|R(case-9)|S(case-9)")

    def test_scenario_single_turn_parallel_delegation_and_isolation(self) -> None:
        coord = CoordinatorRunner(
            "support_coordinator",
            [
                SimpleAgent("billing_agent", lambda t, s: {"ok": True, "saw_keys": sorted(s.keys())}, mode="single_turn"),
                SimpleAgent("shipping_agent", lambda t, s: {"eta": "Fri", "saw_keys": sorted(s.keys())}, mode="single_turn"),
                SimpleAgent("returns_agent", lambda t, s: {"clarified": s.get("clarification")}, mode="task"),
            ],
        )
        self.assertIn("request_task_billing_agent", coord.generated_tools)

        par_turn = coord.delegate_turn(
            [
                {"tool": "request_task_billing_agent", "task": "Check charge"},
                {"tool": "request_task_shipping_agent", "task": "Track box"},
            ]
        )
        self.assertTrue(par_turn["executed_in_parallel"])
        self.assertEqual(
            par_turn["coordinator_results"]["request_task_billing_agent"]["saw_keys"],
            ["delegated_task"],
        )
        self.assertNotIn("internal_reasoning", str(par_turn["coordinator_results"]))
        self.assertEqual(len(par_turn["audit_branches"]), 2)

        seq_turn = coord.delegate_turn(
            [
                {"tool": "request_task_returns_agent", "task": "Return item"},
                {"tool": "request_task_billing_agent", "task": "Refund status"},
            ],
            user_clarification_fn=lambda _name: "Order #77",
        )
        self.assertFalse(seq_turn["executed_in_parallel"])
        self.assertEqual(
            seq_turn["coordinator_results"]["request_task_returns_agent"]["clarified"],
            "Order #77",
        )

    def test_scenario_leaf_node_constraint_rejects_nested_sub_agents(self) -> None:
        child = SimpleAgent("leaf", lambda x, _s: x)
        with self.assertRaises(ValueError):
            SimpleAgent("bad_task", lambda x, _s: x, mode="task", sub_agents=[child])
        with self.assertRaises(ValueError):
            SimpleAgent("bad_single", lambda x, _s: x, mode="single_turn", sub_agents=[child])

    def test_demo_runs_cleanly(self) -> None:
        out = run_orchestration_demo()
        self.assertTrue(out["loop_exited_early"])
        self.assertTrue(out["coordinator_ran_parallel"])
        self.assertIn("billing_agent", out["graph_output"])


if __name__ == "__main__":
    unittest.main()
