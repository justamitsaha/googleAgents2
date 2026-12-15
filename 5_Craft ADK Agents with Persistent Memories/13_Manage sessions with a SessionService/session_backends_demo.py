"""Async demo running one Runner over InMemory, SQLite Database, and VertexAi backends."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from session_service_backends import (
    DatabaseSessionService,
    InMemorySessionService,
    Runner,
    Session,
    VertexAiSessionService,
)


def _echo_turn_agent(prompt: str, session: Session) -> tuple[str, dict[str, object]]:
    next_turn = session.state.get("turns", 0) + 1
    return f"Turn {next_turn}: {prompt} (prior events={len(session.events)})", {"turns": next_turn}


async def run_demo() -> dict[str, object]:
    """Exercise all three SessionService backends and verify SQLite durability + cleanup."""
    # 1. InMemorySessionService
    mem_runner = Runner("support_app", InMemorySessionService(), _echo_turn_agent)
    mem_res = await mem_runner.run_turn(user_id="u1", user_message="Hi in-memory", session_id="s-mem")

    # 2. DatabaseSessionService (SQLite) across restart + SQL inspection + delete cleanup
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite+aiosqlite:///{(Path(tmp) / 'my_agent_data.db').as_posix()}"
        db_s1 = DatabaseSessionService(db_url=db_url)
        r1 = Runner("support_app", db_s1, _echo_turn_agent)
        await r1.run_turn(user_id="u1", user_message="First question", session_id="s-sql")

        # Simulated restart: new DatabaseSessionService reading the same DB file
        db_s2 = DatabaseSessionService(db_url=db_url)
        r2 = Runner("support_app", db_s2, _echo_turn_agent)
        sql_turn2 = await r2.run_turn(user_id="u1", user_message="Follow-up", session_id="s-sql")
        counts_before_delete = db_s2.inspect_table_counts()
        await r2.close_session(user_id="u1", session_id="s-sql")
        counts_after_delete = db_s2.inspect_table_counts()

    # 3. VertexAiSessionService
    vertex_service = VertexAiSessionService(
        project="cymbal-prod",
        location="us-central1",
        staging_bucket="gs://cymbal-agent-staging",
        reasoning_engine_id="re-90210",
    )
    vertex_runner = Runner("support_app", vertex_service, _echo_turn_agent)
    vertex_res = await vertex_runner.run_turn(user_id="u1", user_message="Hi Vertex", session_id="s-vtx")

    return {
        "in_memory_turns": mem_res["state"]["turns"],
        "sqlite_resumed_reply": sql_turn2["reply"],
        "sqlite_counts_before_delete": counts_before_delete,
        "sqlite_counts_after_delete": counts_after_delete,
        "vertex_runtime_resource": vertex_service.runtime_resource,
        "vertex_event_count": vertex_res["event_count"],
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_demo()), indent=2))
