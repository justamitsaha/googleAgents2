"""Async unit tests mapped to specs/adk-code-executor-workflow.md."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from adk_code_workflow import (
    AgentEngineSandboxCodeExecutor,
    BuiltInCodeExecutor,
    Content,
    InMemoryArtifactService,
    InMemoryMemoryService,
    InMemorySessionService,
    LlmAgent,
    Part,
    Runner,
    SandboxBackendRegistry,
)
from financial_analyst_demo import financial_planner, run_financial_analyst_session


class AdkCodeWorkflowTests(unittest.IsolatedAsyncioTestCase):
    """Validates region rules, stateful vs stateless executors, run_async events, and cleanup."""

    async def test_scenario_sandbox_executor_requires_us_central1(self) -> None:
        reg = SandboxBackendRegistry()
        eu_name = reg.create_sandbox(
            project="p",
            location="europe-west1",
            engine_id="e1",
            session_id="s1",
        )
        with self.assertRaises(ValueError):
            AgentEngineSandboxCodeExecutor(eu_name, reg)

        us_name = reg.create_sandbox(
            project="p",
            location="us-central1",
            engine_id="e1",
            session_id="s2",
        )
        executor = AgentEngineSandboxCodeExecutor(us_name, reg)
        self.assertEqual(executor.sandbox_resource_name, us_name)

    async def test_scenario_sandbox_persists_state_while_builtin_is_stateless(self) -> None:
        # 1. AgentEngineSandboxCodeExecutor persists `portfolio` from Turn 1 to Turn 2
        res = await run_financial_analyst_session()
        self.assertEqual(res["answers"][0], "Dataset ready: Loaded 4 positions")
        self.assertEqual(res["answers"][1], "Portfolio mean computed: Mean return=0.7%")

        # 2. BuiltInCodeExecutor does NOT persist `portfolio` between Turn 1 and Turn 2
        session_svc = InMemorySessionService()
        await session_svc.create_session(app_name="app", user_id="u1", session_id="s1")
        builtin_agent = LlmAgent(
            name="proto",
            model="gemini-2.5-flash",
            description="Proto",
            instruction="Compute",
            code_executor=BuiltInCodeExecutor(),
            planner_fn=financial_planner,
        )
        runner = Runner(
            agent=builtin_agent,
            app_name="app",
            session_service=session_svc,
            artifact_service=InMemoryArtifactService(),
            memory_service=InMemoryMemoryService(),
        )
        turn2_out = ""
        for prompt in ("Load dataset", "Compute mean"):
            async for ev in runner.run_async(
                user_id="u1",
                session_id="s1",
                new_message=Content(role="user", parts=[Part(text=prompt)]),
            ):
                if ev.is_final_response() and ev.content:
                    turn2_out = ev.content.parts[0].text
        self.assertIn("NameError", turn2_out)

    async def test_scenario_run_async_emits_intermediate_and_final_events(self) -> None:
        res = await run_financial_analyst_session()
        self.assertEqual(
            res["event_kinds"],
            [
                "code_generated",
                "code_result",
                "final_response",
                "code_generated",
                "code_result",
                "final_response",
            ],
        )

    async def test_scenario_try_finally_deletes_sandbox_on_exception(self) -> None:
        reg = SandboxBackendRegistry()
        sbx = reg.create_sandbox(
            project="p",
            location="us-central1",
            engine_id="e1",
            session_id="s-err",
        )
        session_svc = InMemorySessionService()
        await session_svc.create_session(app_name="app", user_id="u1", session_id="s1")

        failing_agent = LlmAgent(
            name="fail",
            model="gemini-2.5-flash",
            description="Fail mid-run",
            instruction="Compute",
            code_executor=AgentEngineSandboxCodeExecutor(sbx, reg),
            planner_fn=lambda _t, _h: {"raise_error": "Boom"},
        )
        runner = Runner(
            agent=failing_agent,
            app_name="app",
            session_service=session_svc,
            artifact_service=InMemoryArtifactService(),
            memory_service=InMemoryMemoryService(),
        )
        with self.assertRaises(RuntimeError):
            try:
                async for _ in runner.run_async(
                    user_id="u1",
                    session_id="s1",
                    new_message=Content(role="user", parts=[Part(text="Trigger error")]),
                ):
                    pass
            finally:
                reg.delete(sbx)

        self.assertEqual(reg.list_sandboxes(), [])

    async def test_scenario_periodic_idle_sweep_deletes_stale_sandboxes(self) -> None:
        t0 = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)
        reg = SandboxBackendRegistry()
        stale = reg.create_sandbox(project="p", location="us-central1", engine_id="e1", session_id="old", now=t0)
        fresh = reg.create_sandbox(
            project="p",
            location="us-central1",
            engine_id="e1",
            session_id="active",
            now=t0 + timedelta(minutes=50),
        )
        deleted = reg.sweep_idle(now=t0 + timedelta(minutes=60), idle_timeout=timedelta(minutes=30))
        self.assertEqual(deleted, [stale])
        self.assertEqual(reg.list_sandboxes(), [fresh])


if __name__ == "__main__":
    unittest.main()
