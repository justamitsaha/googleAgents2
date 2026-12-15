# Runner Setup, Multi-Turn Flow & Cleanup

## ADK `Runner` Services
- `Runner` wires `agent`, `session_service`, `artifact_service`, and `memory_service`.
- `InMemorySessionService`, `InMemoryArtifactService`, and `InMemoryMemoryService` suit dev/testing (lost on restart).
- **Production swap**: Replace `InMemoryMemoryService` with a persistent vector store such as **Agent Memory Bank**.

## Multi-Turn `run_async` Pattern
- Create session via `await session_service.create_session(app_name=..., user_id=..., session_id=...)`.
- Iterate `async for event in runner.run_async(...)` and read `event.content.parts[0].text` when `event.is_final_response()` is true.
- **Dual persistence**: `session_service` tracks conversation history while the sandbox retains in-memory data/variables across turns (no CSV reload needed on turn 2).

## Resource Cleanup & Cost Control
- Both sandboxes and Agent Engines are billable resources.
- Delete single sandbox: `client.agent_engines.sandboxes.delete(name=sandbox_resource_name)`.
- Cascade delete engine + all sandboxes: `agent_engine.delete(force=True)`.
- **Operational habits**: Wrap sessions in **`try/finally`** so cleanup runs even on exceptions, and run a periodic idle-sandbox sweep in production (TTL acts as final safety net).
