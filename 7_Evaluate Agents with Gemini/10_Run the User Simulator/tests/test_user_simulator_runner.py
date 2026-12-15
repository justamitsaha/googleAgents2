"""Unit tests mapped 1-to-1 to specs/user_simulator_runner.md scenarios."""

from __future__ import annotations

import unittest

from user_simulator_demo import run_demo
from user_simulator_runner import (
    CaseSpec,
    LiveRegisteredAgent,
    MutableToolBackend,
    SimulatorConfig,
    UserSimulatorRunner,
)


class TestUserSimulatorRunner(unittest.TestCase):
    """Offline tests for User Simulator loop, default caps, and non-prod tool guards."""

    def test_scenario_1_runs_until_resolved_and_records_traces(self) -> None:
        """Simulator clarifies vague instance over 2 turns and records real tool calls."""
        backend = MutableToolBackend(environment="staging_non_prod")
        agent = LiveRegisteredAgent(version_id="v1", backend=backend)
        runner = UserSimulatorRunner(SimulatorConfig())
        case = CaseSpec(
            case_id="disambiguate_vm",
            starting_prompt="My instance is down.",
            conversation_plan="Clarify it is main production VM when asked.",
        )

        session = runner.run_case(case=case, agent=agent)
        self.assertEqual(session.stop_reason, "resolved")
        self.assertEqual(len(session.traces), 2)
        self.assertEqual(session.traces[0].tool_calls, ())
        self.assertEqual(session.traces[1].tool_calls[0].tool_name, "lookup_resource")

    def test_scenario_2_default_max_turns_5_prevents_infinite_loops(self) -> None:
        """Default SimulatorConfig enforces max_turns=5 when agent never resolves."""
        default_cfg = SimulatorConfig()
        self.assertEqual(default_cfg.max_turns, 5)

        backend = MutableToolBackend(environment="staging_non_prod")
        agent = LiveRegisteredAgent(version_id="v_stuck", backend=backend, force_never_resolve=True)
        runner = UserSimulatorRunner(default_cfg)
        session = runner.run_case(
            case=CaseSpec("loop", "Still broken", "Never accept answer"),
            agent=agent,
        )
        self.assertEqual(len(session.traces), 5)
        self.assertEqual(session.stop_reason, "max_turns_reached")

    def test_scenario_3_real_tool_execution_mutates_configured_backend(self) -> None:
        """Registered agent invokes live tools during simulation, changing backend state."""
        backend = MutableToolBackend(environment="staging_non_prod")
        agent = LiveRegisteredAgent(version_id="v1", backend=backend)
        runner = UserSimulatorRunner(SimulatorConfig())
        case = CaseSpec(
            case_id="escalate_checkout",
            starting_prompt="Checkout is broken and urgent!",
            conversation_plan="Urgently escalate immediately.",
        )

        session = runner.run_case(case=case, agent=agent)
        self.assertEqual(session.stop_reason, "resolved")
        self.assertEqual(len(backend.executed_mutations), 1)
        self.assertEqual(backend.executed_mutations[0]["tool"], "escalate_ticket")
        self.assertEqual(backend.executed_mutations[0]["env"], "staging_non_prod")

    def test_scenario_4_safety_check_flags_production_tool_endpoints(self) -> None:
        """RuntimeError alerts when production tools run without non-prod safeguards."""
        prod_backend = MutableToolBackend(environment="production")
        prod_agent = LiveRegisteredAgent(version_id="v_prod", backend=prod_backend)
        runner = UserSimulatorRunner(SimulatorConfig())
        case = CaseSpec("c1", "Urgent", "Escalate")

        with self.assertRaises(RuntimeError):
            runner.run_case(case=case, agent=prod_agent, require_non_prod_tools=True)
        self.assertEqual(len(prod_backend.executed_mutations), 0)

    def test_scenario_5_increasing_max_turns_supports_deeper_flows(self) -> None:
        """Raising max_turns above 5 completes multi-step troubleshooting flows cleanly."""
        backend = MutableToolBackend(environment="staging_non_prod")
        agent = LiveRegisteredAgent(
            version_id="v_deep",
            backend=backend,
            turns_before_resolve=6,
        )
        deep_runner = UserSimulatorRunner(SimulatorConfig(max_turns=7))
        case = CaseSpec(
            case_id="deep_trace",
            starting_prompt="Check step 1 of my Cloud SQL diagnostic",
            conversation_plan="Multi-step deep diagnostic",
        )

        # Should fail to resolve under default 5, succeed under configured 7
        bounded_runner = UserSimulatorRunner(SimulatorConfig())
        self.assertEqual(
            bounded_runner.run_case(case=case, agent=agent).stop_reason,
            "max_turns_reached",
        )
        completed = deep_runner.run_case(
            case=CaseSpec("deep_vm", "Diagnose main VM step by step", "step diagnostic vm"),
            agent=agent,
        )
        self.assertEqual(len(completed.traces), 6)
        self.assertEqual(completed.stop_reason, "resolved")

    def test_demo_runs_cleanly(self) -> None:
        """Verify end-to-end User Simulator demo completes cleanly offline."""
        out = run_demo()
        self.assertTrue(out["prod_guard_triggered"])
        self.assertEqual(out["resolved_session"]["stop_reason"], "resolved")
        self.assertEqual(out["bounded_session"]["turns"], 5)
        self.assertEqual(out["bounded_session"]["stop_reason"], "max_turns_reached")


if __name__ == "__main__":
    unittest.main()
