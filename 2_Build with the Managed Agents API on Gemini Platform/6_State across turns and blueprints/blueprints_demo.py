"""Demonstrates multi-turn state reuse (prev_id + env_id) and 5 blueprints from one core."""

from __future__ import annotations

import json
from typing import Any

from state_and_blueprints import (
    AgentBlueprintFactory,
    EnvironmentWorkspace,
    IterationState,
    StatefulDataPlane,
)


def cymbal_multi_turn_stepper(
    user_input: str,
    history: list[dict[str, str]],
    workspace: EnvironmentWorkspace,
    iter_state: IterationState,
) -> dict[str, Any]:
    """Demonstrates transient iteration scratch vs persistent sandbox & dialogue state."""
    saw_prior_scratch = "step_token" in iter_state.transient_scratch
    iter_state.transient_scratch["step_token"] = f"iter-{iter_state.iteration_index}"

    if "followup" in user_input.lower() or "draft" in user_input.lower():
        try:
            saved_skus = workspace.read_file("top5_declines.json")
            return {
                "done": True,
                "saw_prior_scratch": saw_prior_scratch,
                "answer": f"Drafted reorder memo using persisted file ({saved_skus}) and {len(history)} turns.",
                "note": "Reused Turn 1 sandbox file",
            }
        except FileNotFoundError:
            return {
                "done": True,
                "saw_prior_scratch": saw_prior_scratch,
                "answer": f"No sandbox file found (fresh sandbox), though dialogue has {len(history)} turns.",
                "note": "Missing Turn 1 file due to new environment",
            }

    if iter_state.iteration_index == 1:
        workspace.write_file("top5_declines.json", json.dumps(["UMB-101", "UMB-102", "UMB-103", "UMB-104", "UMB-105"]))
        return {"done": False, "saw_prior_scratch": saw_prior_scratch, "note": "Wrote top5_declines.json"}

    loaded = workspace.read_file("top5_declines.json")
    return {
        "done": True,
        "saw_prior_scratch": saw_prior_scratch,
        "answer": f"Turn 1 complete: saved {loaded}",
        "note": "Read top5_declines.json in iteration 2",
    }


if __name__ == "__main__":
    plane = StatefulDataPlane(step_fn=cymbal_multi_turn_stepper)

    turn1 = plane.create(agent="cymbal-composite", input="Analyze Q3 Northeast umbrella decline.")
    turn2_reused = plane.create(
        agent="cymbal-composite",
        input="Draft a reorder memo as followup.",
        previous_interaction_id=turn1.id,
        environment=turn1.environment,
    )
    turn2_forgot_env = plane.create(
        agent="cymbal-composite",
        input="Draft a reorder memo as followup.",
        previous_interaction_id=turn1.id,
        environment=None,
    )

    factory = AgentBlueprintFactory()
    composite = factory.build("composite")
    print(json.dumps({
        "turn2_reused_answer": turn2_reused.answer,
        "turn2_forgot_env_answer": turn2_forgot_env.answer,
        "total_sandboxes_provisioned": plane.provision_count,
        "composite_sources_count": len(composite.sources),
        "composite_tools_count": len(composite.tools),
    }, indent=2))
