# Integrating Code Execution into Agent Workflows

## Purpose of This Document

Knowing how to call `sandboxes.execute_code()` directly is useful for custom scripts, but in an ADK workflow you rarely want to wire the code-generation, execution, output-parsing, and error-recovery loop by hand. At the same time, plugging code execution into an ADK agent introduces production subtleties: choosing between isolated vs. in-process executors, matching the strict region requirement, and ensuring billable sandboxes never leak when a user session throws an error.

**The purpose of this document** is to explain how ADK integrates sandboxed code execution into `LlmAgent` workflows—contrasting **`AgentEngineSandboxCodeExecutor`** with **`BuiltInCodeExecutor`**, explaining **dual multi-turn persistence** across `Runner.run_async`, and establishing **`try/finally` + idle-sweep cleanup** habits—demonstrated offline through a financial analyst workflow in this folder.

### What This Document Covers
1. **Direct SDK vs. ADK Orchestration**: When to write your own execution loop vs. handing it to an ADK `code_executor`.
2. **Choosing Between ADK's Two Code Executors**: Comparing `AgentEngineSandboxCodeExecutor` (`us-central1`, stateful, isolated) vs. `BuiltInCodeExecutor` (stateless, in-process).
3. **`Runner` Services, `run_async` & Dual Persistence**: How `session_service` and the sandbox collaborate across turns.
4. **Resource Cleanup & Cost Control**: Using `try/finally`, `delete(force=True)`, and periodic idle sweeps.
5. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`adk_code_workflow.py`](adk_code_workflow.py), [`financial_analyst_demo.py`](financial_analyst_demo.py), and [`tests/test_adk_code_workflow.py`](tests/test_adk_code_workflow.py).
6. **Local Verification**: Running the async offline test suite and financial analyst demo.
7. **Applying These Principles From Scratch in Any New Project**: A practical checklist for deploying ADK code-executing agents safely.

---

## 1. Direct SDK vs. ADK Orchestration & Choosing an Executor

- **Direct Gemini SDK calls:** Your application drives the loop—calling `execute_code` explicitly and passing outputs onward (best for non-ADK apps or custom deterministic pipelines).
- **ADK Orchestration:** Assign a `code_executor` to an `LlmAgent`, and ADK handles the *generate → `execute_code` → interpret → answer* cycle automatically.

### Two ADK Code Executors

| Executor | Execution Environment | State Across Turns | Region Constraint | Best For |
|---|---|---|---|---|
| **`AgentEngineSandboxCodeExecutor`** | Managed isolated sandbox (`projects/.../codeSessions/...`) | **Yes** (variables & files persist) | **Requires `us-central1`** (other regions error at runtime) | Production enterprise workloads on real data |
| **`BuiltInCodeExecutor`** | In-process with the agent (no sandbox isolation) | **No** (stateless per call) | None | Local prototyping / low-risk tasks |

### Five-Stage Execution Flow (`AgentEngineSandboxCodeExecutor`)
1. Analyst prompts `LlmAgent`.
2. `LlmAgent` synthesizes Python and passes it to `AgentEngineSandboxCodeExecutor`.
3. Executor runs `execute_code()` inside the isolated `us-central1` sandbox.
4. Sandbox streams chunked bytes (`stdout`, `stderr`, generated files).
5. Executor parses chunks back into context and `LlmAgent` emits the synthesized final answer.

---

## 2. `Runner` Services, Multi-Turn `run_async` & Dual Persistence

```mermaid
sequenceDiagram
    participant User
    participant Runner as ADK Runner (Session + Artifact + Memory)
    participant Agent as LlmAgent (financial_analyst)
    participant Exec as AgentEngineSandboxCodeExecutor (us-central1)

    User->>Runner: run_async(user_id, session_id, new_message)
    Runner->>Agent: Invoke turn with session dialogue
    Agent->>Exec: Generated Python code
    Exec-->>Agent: Parsed stdout / file chunks (state kept in sandbox)
    Agent-->>Runner: Final response (event.is_final_response() == True)
    Runner-->>User: Synthesized answer
    Note over Runner,Exec: try/finally guarantees sandbox deletion even on exception
```

### Wiring the ADK `Runner`
`Runner` coordinates four pluggable services: `agent`, `session_service`, `artifact_service`, and `memory_service`.
- **Development/testing:** `InMemorySessionService`, `InMemoryArtifactService`, and `InMemoryMemoryService` keep everything fast and self-contained (reset on process restart).
- **Production swap:** Replace `InMemoryMemoryService` with a persistent vector store such as **Agent Memory Bank** (and back sessions with a persistent session service).

### Multi-Turn `run_async` Pattern & Dual Persistence
1. Create a session via `await session_service.create_session(app_name=..., user_id=..., session_id=...)`.
2. Iterate `async for event in runner.run_async(...)` and read `event.content.parts[0].text` when **`event.is_final_response()`** is `True`.
3. **Dual persistence in action:** `session_service` preserves the multi-turn conversation history while the `us-central1` sandbox retains in-memory Python variables across turns—so Turn 2 computes immediately on datasets loaded in Turn 1 without reloading CSVs.

---

## 3. Resource Cleanup & Cost Control

Both sandboxes and parent Agent Engines are **billable cloud resources**:
- **Delete one sandbox:** `client.agent_engines.sandboxes.delete(name=sandbox_resource_name)`
- **Cascade delete an engine + all sandboxes:** `agent_engine.delete(force=True)`

**Two mandatory production habits:**
1. Wrap every interactive sandbox session in a **`try / finally`** block so cleanup runs even when a mid-session turn raises an exception.
2. Run a **periodic idle-sandbox sweep** in production to terminate abandoned sessions promptly rather than waiting up to 14 days for the TTL safety net.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the async ADK `Runner`, both executors, and cleanup guarantees offline:

1. **Workflow & Executor Engine ([`adk_code_workflow.py`](adk_code_workflow.py)):**
   - `AgentEngineSandboxCodeExecutor` validates `REQUIRED_SANDBOX_REGION = "us-central1"` (raising `ValueError` on `"europe-west1"`) and executes isolated code against a persistent `SandboxRecord.namespace` while updating `last_active_at`.
   - `BuiltInCodeExecutor` runs in-process with a fresh ephemeral namespace per call (proving Turn 2 raises `NameError` when relying on Turn 1 variables).
   - `Runner.run_async()` wires `LlmAgent`, `InMemorySessionService`, `InMemoryArtifactService`, and `InMemoryMemoryService`, yielding `"code_generated"`, `"code_result"`, and `"final_response"` (`is_final_response() == True`).
   - `SandboxBackendRegistry.sweep_idle()` removes sandboxes idle longer than `idle_timeout`.
2. **Financial Analyst Demo ([`financial_analyst_demo.py`](financial_analyst_demo.py)):**
   - Creates a `us-central1` sandbox, runs a 2-turn `run_async` session (*"Load the quarterly portfolio returns dataset."* → *"Compute the mean return from the loaded portfolio."*), and guarantees `registry.delete(sandbox_name)` inside `try/finally`.
3. **1-to-1 Gherkin Verification ([`tests/test_adk_code_workflow.py`](tests/test_adk_code_workflow.py) & [`specs/adk-code-executor-workflow.md`](specs/adk-code-executor-workflow.md)):**
   - Async `IsolatedAsyncioTestCase` suite verifying `us-central1` region enforcement, stateful vs. stateless executor behavior, `run_async` event progression, `try/finally` deletion on exception, and periodic idle-sandbox sweeps.

---

## 5. Local Verification

From this lesson directory, run the offline async tests and financial analyst demo:
- **Run all 5 async tests:** `python -m unittest discover -s tests -v`
- **Run the financial analyst workflow demo:** `python financial_analyst_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When wiring code execution into a new ADK agent project:

1. **Use `AgentEngineSandboxCodeExecutor` in `us-central1` for production:** Keep `BuiltInCodeExecutor` strictly for local non-sensitive prototyping where cross-turn state and isolation aren't required.
2. **Keep `Runner` service wiring modular:** Start with `InMemory*` services for unit tests and local runs, and swap in persistent session/artifact services plus **Agent Memory Bank** for production.
3. **Filter streamed events with `event.is_final_response()`:** Surface intermediate `code_generated`/`code_result` events only for trace logs/UI indicators, and present `is_final_response()` text to the end user.
4. **Enforce `try/finally` + an idle sweeper:** Always delete sandboxes on session exit or exception, and run a scheduled sweep for orphaned sessions.
5. **Verify async events and failure cleanup with `IsolatedAsyncioTestCase`:** Test mid-turn exceptions, region checks, and stateless vs. stateful assumptions offline before deploying.
