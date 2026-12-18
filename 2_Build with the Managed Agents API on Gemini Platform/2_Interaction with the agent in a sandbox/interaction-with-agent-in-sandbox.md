# Interacting with the Agent in a Sandbox

## Purpose of This Document

When you deploy an agent on a managed platform, mixing **agent configuration** (who the agent is and what it is allowed to touch) with **runtime execution** (running a single user conversation) creates brittle systems that are hard to reuse, govern, and update.

**The purpose of this document** is to explain how the **Managed Agents API** separates responsibilities into two distinct planes—the **Control Plane (`Agents API`)** and the **Data Plane (`Interactions API`)**—why creating an agent uses a **Long-Running Operation (LRO)** pattern, what runtime pillars the platform operates on your behalf, and how these concepts are modeled offline in this folder's Cymbal Retail example.

### What This Document Covers
1. **Control Plane (`Agents API`) vs. Data Plane (`Interactions API`)**: Why you define an agent once and run it many times, plus how LRO polling works.
2. **What the Platform Runs for You**: The 4 runtime pillars behind every managed reason-act loop.
3. **Responsibility Boundary & 4-Layer Capability Stack**: Where your configuration ("Intent") ends and the platform's managed runtime begins.
4. **End-to-End Walkthrough of the Reference Files**: How [`managed_agents_runtime.py`](managed_agents_runtime.py), [`cymbal_managed_agent.py`](cymbal_managed_agent.py), and [`tests/test_control_data_planes.py`](tests/test_control_data_planes.py) simulate the entire lifecycle offline.
5. **Local Verification**: Running the unit tests and Cymbal Retail demo locally.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for designing clean Control/Data Plane boundaries in new agent projects.

---

## 1. Control Plane vs. Data Plane

The central design pattern of the Managed Agents API is **"define once, run many times"**:

```mermaid
sequenceDiagram
    participant Dev as Developer / Caller
    participant CP as Control Plane (Agents API)
    participant DP as Data Plane (Interactions API)
    participant Orch as Platform Orchestrator & Sandbox

    Dev->>CP: client.agents.create(id="cymbal-merch-analyst", ...)
    CP-->>Dev: LRO handle (done=False)
    Dev->>CP: poll operation until done=True
    CP-->>Dev: Persisted AgentDefinition

    Dev->>DP: client.interactions.create(agent="cymbal-merch-analyst", input="...")
    DP->>CP: Load stored AgentDefinition
    DP->>Orch: Provision sandbox + mount skills + bind tools (built-in, MCP, local)
    Orch->>Orch: Reason-Act loop until final answer
    Orch-->>Dev: Ephemeral InteractionResponse
```

### The Control Plane (`Agents API`) — Persistent Configuration
- **Purpose:** Create, read, update, and delete reusable agent definitions (`client.agents.*`).
- **What it stores:** The agent's persona and rules (`system_instruction`), allowed tools, and environment bounds (permitted mounts and network allowlists).
- **Persistence:** Configurations remain stored on the control plane until explicitly deleted (`client.agents.delete(...)`).
- **Why `create` returns a Long-Running Operation (LRO):** Provisioning and registering a managed agent configuration is asynchronous. Calling `client.agents.create(...)` returns an LRO handle (`done=False`), **not** the final usable agent. Your code polls the operation until `done=True` before invoking interactions against that agent ID.

```python
# Control plane: define the agent once (returns an LRO handle to poll).
op = client.agents.create(id="cymbal-merch-analyst", base_agent=..., system_instruction=...)
```

### The Data Plane (`Interactions API`) — Ephemeral Execution
- **Purpose:** Execute an agent at runtime for a single conversation or analytical job (`client.interactions.create(...)`).
- **How it works:** Fetches the stored agent configuration from the control plane, hands it to the managed harness and runtime (tools, mounted skills, filesystem), drives the **reason-act loop**, and returns the final response.
- **Lifecycle:** Ephemeral per run—every interaction gets its own execution trace and output without mutating the underlying agent definition.

```python
# Data plane: run the stored agent as often as you like.
client.interactions.create(agent="cymbal-merch-analyst", input="Umbrella sales dropped 18%...")
```

---

## 2. What the Platform Runs for You

When you call `client.interactions.create(...)`, you do not write the execution loop or manage container infrastructure. The platform operates four runtime pillars automatically:

1. **Orchestrator:** Drives each step of the reason-act loop (reason → tool call → observation → next reason) and decides when to halt.
2. **Secure, stateful sandbox:** Isolates generated code execution and persists intermediate files safely inside the environment.
3. **Scoped credential delivery:** Supplies credentials to authorized external systems without exposing raw secrets inside the sandbox environment.
4. **Network access control:** Enforces outbound allowlists to block unauthorized external calls and reduce exfiltration risk.

---

## 3. Responsibility Boundary & Capability Stack

Separating intent from runtime turns complex workflows (like Cymbal Retail's sales-and-inventory diagnosis) into declarative configuration rather than custom infrastructure code:

- **You provide (The Intent):** System instructions (persona & rules), the exact set of allowed tools, and environment bounds (permitted files/buckets and network destinations).
- **The platform provides (The Runtime):** Sandbox provisioning and teardown, reason-act orchestration, state management, and tool-call dispatch.

| Stack Layer | Owner | Responsibility |
|---|---|---|
| **4. Composition & configuration** | You (Intent) | System instructions, tool selection, multi-turn behavior |
| **3. Skills & Skill registry** | Platform (Runtime) | Mounts files and domain data into the sandbox |
| **2. Tools (3 kinds)** | Platform (Runtime) | Dispatches **built-in**, **MCP**, and **local** function tools |
| **1. Managed environment / sandbox** | Platform (Runtime) | Isolated code execution and local filesystem |

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models both planes and the 3-kind tool orchestrator locally in pure Python:

1. **Control & Data Plane Engine ([`managed_agents_runtime.py`](managed_agents_runtime.py)):**
   - **`AgentsControlPlane`:** Implements `create()`, `poll_operation()`, `get()`, `update()`, and `delete()`. New agents stay in `_pending_defs` with `done=False` until polled to completion, mirroring real LRO semantics; calling `delete()` removes the agent so subsequent interactions raise `KeyError`.
   - **`InteractionsDataPlane`:** Loads the stored `AgentDefinition`, creates an `EphemeralSandbox` seeded with `EnvironmentBounds`, and runs the reason-act loop up to `max_steps`. If the planner tries to invoke an undeclared tool, the orchestrator raises `PermissionError`.
   - **`ToolSpec` (3 tool kinds):** Supports `"built_in"` (receives the `sandbox` filesystem handle), `"mcp"` (external service call), and `"local"` (pure Python logic).
2. **Cymbal Retail Reference Agent ([`cymbal_managed_agent.py`](cymbal_managed_agent.py)):**
   - `create_cymbal_client()` registers `"cymbal-merch-analyst"` on the Control Plane via LRO polling with three tools—`read_mounted_file` (`built_in`), `inventory_mcp` (`mcp`), and `classify_decline` (`local`)—plus mounted Q3 sales JSON.
   - `cymbal_reason_act_planner()` demonstrates the multi-step reason-act trace across all 3 tool kinds before returning the final `"STOCK_PROBLEM"` diagnosis.
3. **1-to-1 Gherkin Verification ([`tests/test_control_data_planes.py`](tests/test_control_data_planes.py) & [`specs/control-and-data-planes.md`](specs/control-and-data-planes.md)):**
   - Verifies LRO polling (`done=False` → `done=True`), defining once and running multiple independent interactions, dispatching all 3 tool kinds in order (`["built_in", "mcp", "local"]`), blocking interactions after `delete()`, and rejecting unpermitted tools with `PermissionError`.

---

## 5. Local Verification

From this lesson directory, run the offline tests and demo script:
- **Run all 5 tests:** `python -m unittest discover -s tests -v`
- **Run the Cymbal Retail Control/Data Plane demo:** `python cymbal_managed_agent.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When building a new agent system on a managed platform (or designing your own runtime), apply these habits from the start:

1. **Keep configuration separate from execution:** Store persona instructions, tool allowlists, and environment bounds in a versioned control-plane definition rather than hardcoding them inside every request handler.
2. **Always handle LROs explicitly:** Treat `create`/`update` operations as asynchronous—poll until `done=True` (with timeouts/error handling) before routing live traffic to an agent ID.
3. **Classify tools into clear boundaries:** Separate sandbox/filesystem actions (`built_in`), external authenticated integrations (`mcp`), and deterministic computation (`local`) so each tool gets only the context and credentials it needs.
4. **Enforce an explicit tool allowlist in the orchestrator:** Never execute a tool name returned by a planner/LLM without verifying it belongs to the stored `AgentDefinition.tools`.
5. **Mirror the Control/Data Plane contract in offline tests:** Use a lightweight in-memory client and deterministic planner stub (like `ManagedAgentsClient`) to verify LRO transitions, deletion semantics, and multi-step tool traces before calling live APIs.
