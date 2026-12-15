"""Multi-turn financial analyst demo with ADK Runner and guaranteed try/finally cleanup."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from adk_code_workflow import (
    AgentEngineSandboxCodeExecutor,
    Content,
    InMemoryArtifactService,
    InMemoryMemoryService,
    InMemorySessionService,
    LlmAgent,
    Part,
    Runner,
    SandboxBackendRegistry,
)


def financial_planner(user_text: str, _history: list[Content]) -> dict[str, Any]:
    """Simulate LlmAgent choosing code snippets for Turn 1 (load) and Turn 2 (compute)."""
    lowered = user_text.lower()
    if "mean" in lowered or "compute" in lowered:
        return {
            "code": (
                "import statistics\n"
                "mean_ret = round(statistics.mean(portfolio), 3)\n"
                "print(f'Mean return={mean_ret}%')"
            ),
            "synthesize": lambda res: f"Portfolio mean computed: {res['stdout']}" if res["ok"] else res["stderr"],
        }
    return {
        "code": "portfolio = [1.2, -0.8, 0.5, 1.9]\nprint(f'Loaded {len(portfolio)} positions')",
        "synthesize": lambda res: f"Dataset ready: {res['stdout']}",
    }


async def run_financial_analyst_session(force_turn2_error: bool = False) -> dict[str, Any]:
    registry = SandboxBackendRegistry()
    sandbox_name = registry.create_sandbox(
        project="cymbal-prod",
        location="us-central1",
        engine_id="eng-001",
        session_id="cs-100",
    )

    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name="enterprise_app",
        user_id="analyst_1",
        session_id="session_001",
    )

    agent = LlmAgent(
        name="financial_analyst",
        model="gemini-2.5-flash",
        description="Analyzes portfolio data using code execution",
        instruction="You are a financial analyst. Use code to compute metrics.",
        code_executor=AgentEngineSandboxCodeExecutor(sandbox_name, registry),
        planner_fn=(
            (lambda text, hist: {"raise_error": "Simulated mid-session failure"} if "mean" in text.lower() else financial_planner(text, hist))
            if force_turn2_error
            else financial_planner
        ),
    )

    runner = Runner(
        agent=agent,
        app_name="enterprise_app",
        session_service=session_service,
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
    )

    answers: list[str] = []
    event_kinds: list[str] = []

    try:
        for prompt in (
            "Load the quarterly portfolio returns dataset.",
            "Compute the mean return from the loaded portfolio.",
        ):
            async for event in runner.run_async(
                user_id="analyst_1",
                session_id="session_001",
                new_message=Content(role="user", parts=[Part(text=prompt)]),
            ):
                event_kinds.append(event.kind)
                if event.is_final_response() and event.content:
                    answers.append(event.content.parts[0].text)
    finally:
        # Guaranteed cleanup even if an exception is raised during the session.
        registry.delete(sandbox_name)

    return {
        "answers": answers,
        "event_kinds": event_kinds,
        "sandboxes_remaining": registry.list_sandboxes(),
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_financial_analyst_session()), indent=2))
