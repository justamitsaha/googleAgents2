"""Offline demo of User Simulator runs, max_turns cap, and live-tool safety checks."""

from __future__ import annotations

import json

from user_simulator_runner import (
    CaseSpec,
    LiveRegisteredAgent,
    MutableToolBackend,
    SimulatorConfig,
    UserSimulatorRunner,
)


def run_demo() -> dict[str, object]:
    """Demonstrate prod-tool safety guard, 2-turn disambiguation, and 5-turn bound."""
    prod_backend = MutableToolBackend(environment="production")
    unsafe_agent = LiveRegisteredAgent(version_id="v_prod", backend=prod_backend)
    runner = UserSimulatorRunner(SimulatorConfig())

    vague_case = CaseSpec(
        case_id="vague_vm",
        starting_prompt="Help, my instance is down.",
        conversation_plan="Only clarify it is your main production VM instance when asked.",
    )

    prod_guard_triggered = False
    try:
        runner.run_case(case=vague_case, agent=unsafe_agent, require_non_prod_tools=True)
    except RuntimeError:
        prod_guard_triggered = True

    # Safe non-production backend executes real tool calls during simulation
    staging_backend = MutableToolBackend(environment="staging_non_prod")
    safe_agent = LiveRegisteredAgent(version_id="v_staging", backend=staging_backend)
    resolved_session = runner.run_case(case=vague_case, agent=safe_agent, require_non_prod_tools=True)

    # Unbounded prompt stops cleanly at default max_turns=5
    loop_agent = LiveRegisteredAgent(
        version_id="v_loop",
        backend=MutableToolBackend(environment="staging_non_prod"),
        force_never_resolve=True,
    )
    bounded_session = runner.run_case(
        case=CaseSpec("stubborn", "Fix everything", "Keep pushing forever"),
        agent=loop_agent,
        require_non_prod_tools=True,
    )

    return {
        "prod_guard_triggered": prod_guard_triggered,
        "resolved_session": {
            "turns": len(resolved_session.traces),
            "stop_reason": resolved_session.stop_reason,
            "real_backend_mutations": staging_backend.executed_mutations,
        },
        "bounded_session": {
            "turns": len(bounded_session.traces),
            "stop_reason": bounded_session.stop_reason,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
