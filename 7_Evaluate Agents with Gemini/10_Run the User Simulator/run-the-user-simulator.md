# Run the User Simulator

## Purpose of This Document

This guide explains how the **User Simulator** turns a static evaluation case into a live, multi-turn conversation against a registered agent—why bounded turn loops and non-production tool isolation are mandatory when running simulations, and how this lesson's offline Python runner models the full loop, trace capture, and safety pre-checks.

## What This Document Covers

- **Why Multi-Turn User Simulation Matters:** Why static prompt-response pairs miss disambiguation, follow-up questions, and multi-step diagnostic flows.
- **The User Simulator Loop & Run Controls:** How `starting_prompt`, `conversation_plan`, `max_turns` (default `5`), `model`, and `model_config` work together to produce a bounded multi-turn `Session` of per-turn `traces`.
- **Half-Simulated Execution & Tool Safety Guardrails:** Why simulated runs execute **real** registered agent versions and **real** tools, why Gemini provides no built-in tool sandbox, and how non-production backend targeting prevents unintended side effects.
- **Architecture & End-to-End Walkthrough:** Mapping the concepts directly to the lesson's specification, runner module, demo script, and Gherkin-aligned unit tests.
- **Local Verification & From-Scratch Adoption:** Offline verification commands and a practical checklist for adopting safe multi-turn user simulation in any new agent project.

---

## Why Static Single-Turn Evals Are Not Enough

Single-turn evaluation datasets assume the user states everything clearly in one message and the agent answers in one shot. Real agentic workflows rarely behave that way:

- A user might open with an ambiguous symptom (*"Help, my instance is down."*) and only reveal whether it is a Compute VM or Cloud SQL database after the agent asks a clarifying question.
- Troubleshooting or escalation workflows often require multiple back-and-forth turns—gathering metrics, confirming details, and then invoking an escalation or lookup tool.
- Hand-scripting fixed turn-by-turn transcripts breaks as soon as an updated agent asks questions in a slightly different order.

A **User Simulator** solves this by decoupling *what the user wants* from *fixed phrasing*. Instead of hardcoding every turn, each evaluation case provides two inputs:

1. **`starting_prompt`:** The exact opening message sent to the agent on Turn 1.
2. **`conversation_plan`:** Behavioral instructions (hidden from the evaluated agent) that guide how the simulated user responds to whatever the agent asks next.

---

## How the User Simulator Loop & Run Controls Work

At runtime, the User Simulator transforms a static case (`starting_prompt` + `conversation_plan`) into a recorded multi-turn **Session** containing immutable per-turn **traces**:

1. **Turn 1 (`starting_prompt`):** The runner sends the case's `starting_prompt` directly to the evaluated agent.
2. **Agent Invocation & Trace Capture:** The agent responds (and may execute one or more tools). The runner records the turn's user message, actual tool calls, and agent response into a turn trace.
3. **Simulated Next Turn:** If the conversation is not yet resolved and the turn budget has not been exhausted, the simulator model reads the agent's latest reply alongside the `conversation_plan` and generates the next simulated user message.
4. **Termination:** The loop stops cleanly as soon as the conversation resolves (`resolved`) **or** when the invocation cap is reached (`max_turns_reached`), storing all per-turn traces in one session.

### Run Settings That Govern Cost, Depth, and Stability

Because an LLM-driven conversation can drift or stall, three deterministic settings control every simulation run:

| Setting | Default / Role | Why It Matters |
|---|---|---|
| **`max_turns`** | `5` (positive integer) | Caps maximum agent invocations per multi-turn run. Prevents infinite loops when an agent never resolves or a stubborn plan keeps pushing. Raise it (for example to `7`) when legitimate diagnostic flows need more than 5 turns. |
| **Simulator `model`** | `"gemini-2.5-flash"` | Identifies the model generating the simulated user's follow-up turns from `conversation_plan` and agent replies. |
| **`model_config`** | `(("temperature", 0.2),)` | Inference parameters guiding the simulated user model (such as low temperature to keep simulated user behavior predictable and on-plan). |

*(In `google-agents-cli` workflows, the equivalent managed flow is `agents-cli eval dataset synthesize`, which generates `user_scenario` cases and plays them against a simulated user up to `--max-turns`, writing multi-turn trace datasets ready for `agents-cli eval grade`.)*

---

## Half-Simulated Execution & The Tool Safety Guardrail

A common misconception is that "running a simulation" puts the entire system inside a harmless mock environment. In reality, a User Simulator run is only **half-simulated**:

- **Simulated side:** The **User Simulator** generates synthetic user messages from `conversation_plan`.
- **Live side:** The platform invokes the **real registered agent version**, which means **every tool call genuinely executes** against whatever backend the agent points to.

Executing real tools is valuable because it produces authentic tool-call traces (`tool_name`, `target_env`, `arguments`) worth grading with multi-turn metrics. However, it introduces a critical operational risk:

> **No Built-In Tool Sandbox:** The Gemini platform provides **no automatic sandbox** to intercept or roll back tool side effects during User Simulator runs.

If an evaluated agent still points at production endpoints (`"production"`), generating evaluation traces can create real support tickets, alter live databases, or trigger production alerts. Therefore:

- Point the evaluated agent version's tools at **eval-safe implementations or non-production backends** (`"staging_non_prod"`) before running simulations.
- Enforce a **deterministic pre-flight check** outside the LLM (`require_non_prod_tools=True`) that inspects the target backend environment and raises `RuntimeError` before Turn 1 if a `"production"` backend is detected.

---

## Architecture & End-to-End Walkthrough

```mermaid
flowchart TD
    Start["Start: CaseSpec + SimulatorConfig"] --> Guard{"require_non_prod_tools and backend.environment == 'production'?"}
    Guard -- "Yes" --> Err["Raise RuntimeError (No built-in sandbox)"]
    Guard -- "No" --> Init["turn_idx = 1; current_user_msg = starting_prompt"]
    Init --> Invoke["LiveRegisteredAgent.invoke(turn_idx, current_user_msg)"]
    Invoke --> Tools["Execute real tools on MutableToolBackend"]
    Tools --> Trace["Record immutable SimulatedTrace"]
    Trace --> CheckRes{"resolved == True?"}
    CheckRes -- "Yes" --> ExitRes["Return SimulatedSession (stop_reason='resolved')"]
    CheckRes -- "No" --> CheckMax{"turn_idx >= config.max_turns?"}
    CheckMax -- "Yes" --> ExitMax["Return SimulatedSession (stop_reason='max_turns_reached')"]
    CheckMax -- "No" --> NextMsg["user_turn_fn(conversation_plan, reply, turn_idx + 1)"]
    NextMsg --> Inc["turn_idx += 1"] --> Invoke
```

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/user_simulator_runner.md`](specs/user_simulator_runner.md) — documents the rationale, flowchart architecture, pinned dependencies, component contracts, and 5 Gherkin acceptance scenarios.
- **Simulation Runner & Safety Guard:** [`user_simulator_runner.py`](user_simulator_runner.py) — offline Python implementation of `SimulatorConfig`, `CaseSpec`, `MutableToolBackend`, `LiveRegisteredAgent`, `default_user_simulator_turn`, and `UserSimulatorRunner`.
- **Walkthrough Demo:** [`user_simulator_demo.py`](user_simulator_demo.py) — runs the production-backend block, a 2-turn staging disambiguation session, and a 5-turn `max_turns_reached` session, printing structured JSON.
- **Gherkin-Mapped Unit Tests:** [`tests/test_user_simulator_runner.py`](tests/test_user_simulator_runner.py) — offline `unittest` suite mapping 1-to-1 to all 5 Gherkin scenarios plus the end-to-end demo check.

### Code Walkthrough (`user_simulator_runner.py` & `user_simulator_demo.py`)

1. **Configuration & Validation (`SimulatorConfig`):**
   Stores `max_turns=5`, `model="gemini-2.5-flash"`, and `model_config=(("temperature", 0.2),)` as a frozen dataclass. `__post_init__` rejects non-positive `max_turns` (`<= 0`) with `ValueError`.
2. **Case & Trace Models (`CaseSpec`, `ToolExecutionRecord`, `SimulatedTrace`, `SimulatedSession`):**
   `CaseSpec` pairs `starting_prompt` with `conversation_plan`. During execution, each turn emits an immutable `SimulatedTrace` capturing `turn_number`, `user_message`, `tool_calls` (as `ToolExecutionRecord` tuples), and `agent_response`. `SimulatedSession` aggregates the traces with `stop_reason` (`"resolved"` or `"max_turns_reached"`).
3. **Real Tool Side-Effect Tracking (`MutableToolBackend`, `LiveRegisteredAgent`):**
   `MutableToolBackend` models either `"production"` or `"staging_non_prod"` and appends every `execute(tool_name, arguments)` call to `executed_mutations`. `LiveRegisteredAgent.invoke` asks for product disambiguation on vague `"down"` prompts, steps through `check_metric` when `turn_number < turns_before_resolve`, and executes real mutations (`escalate_ticket` or `lookup_resource`) before returning `resolved=True`.
4. **Pre-Flight Guard & Loop Execution (`UserSimulatorRunner.run_case`):**
   Before Turn 1, `run_case` checks `if require_non_prod_tools and agent.backend.environment == "production"` and raises `RuntimeError` with zero backend mutations. Otherwise it loops `turn_idx` from `1` to `self.config.max_turns`, calling `default_user_simulator_turn` (or a custom `user_turn_fn`) between unresolved turns.
5. **End-to-End Demo (`run_demo` in `user_simulator_demo.py`):**
   Verifies all three core behaviors in sequence: `prod_guard_triggered: true`, a 2-turn `"resolved"` session that mutates `staging_non_prod` via `lookup_resource`, and a 5-turn `"max_turns_reached"` session when `force_never_resolve=True`.

---

## Local Verification

Run the offline unit test suite and demo script directly from this lesson directory (no network access or API keys required):

```powershell
python -m unittest discover -s tests -v
python user_simulator_demo.py
```

Expected behavior:
- All **6** unit tests in `tests/test_user_simulator_runner.py` pass (`OK`), covering all 5 Gherkin scenarios plus `test_demo_runs_cleanly`.
- `user_simulator_demo.py` outputs JSON showing `"prod_guard_triggered": true`, `"resolved_session"` with `2` turns and one `staging_non_prod` `lookup_resource` mutation, and `"bounded_session"` halted cleanly at `5` turns with `"stop_reason": "max_turns_reached"`.

---

## Applying These Principles From Scratch in Any New Project

Follow this checklist whenever you introduce multi-turn user simulation to a new agent repository:

1. **Isolate Agent Tool Backends Before Simulating:**
   Configure environment-aware tool bindings (for example `staging_non_prod` or eval-safe mock/sandbox endpoints) and add a deterministic pre-flight assertion blocking simulation runs whenever a production target is detected.
2. **Define Multi-Turn Cases as Intent + Plan, Not Rigid Scripts:**
   Separate the Turn 1 `starting_prompt` from the hidden `conversation_plan` so the simulated user can adapt naturally if your agent reorders clarifying questions.
3. **Bound Every Run With Explicit Turn Limits:**
   Enforce a default `max_turns` cap (such as `5`) outside the LLM loop, and only raise it selectively for deep multi-step diagnostic flows that genuinely require additional turns.
4. **Capture Full Per-Turn Traces & Grade With Multi-Turn Metrics:**
   Store `user_message`, executed `tool_calls`, and `agent_response` per turn in an immutable session trace. When using `google-agents-cli` on ADK Python projects, generate and run simulated multi-turn traces with `agents-cli eval dataset synthesize` and grade them with `agents-cli eval grade` using multi-turn metrics (`multi_turn_task_success`, `multi_turn_trajectory_quality`, `multi_turn_tool_use_quality`).
5. **Backstop Simulation Configs With Offline Unit Tests:**
   Write fast deterministic tests verifying your turn-budget bounds, trace capture, and production-endpoint safety guards so no prompt or config change can silently remove side-effect protections.
