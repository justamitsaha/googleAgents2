# Spec: User Simulator Runner & Non-Production Tool Safety

## 1. Background ("Why")

Static single-turn evaluation cases cannot adequately test agents that must clarify ambiguous requests, ask follow-up questions, or execute multi-step diagnostics before reaching a resolution. A **User Simulator** converts a static case definition (`starting_prompt` + `conversation_plan`) into a live, multi-turn conversation so evaluators can inspect full per-turn traces and grade multi-turn behavior.

Two structural risks make deterministic guardrails essential around the User Simulator loop:

1. **Unbounded multi-turn loops:** Without an explicit invocation limit enforced outside the LLM, a stubborn `conversation_plan` or an agent that fails to resolve a request can loop indefinitely, wasting tokens and compute. Enforcing a deterministic `max_turns` cap (default `5`, configurable upward for deeper workflows) guarantees predictable termination.
2. **Half-simulated side effects without a built-in sandbox:** Only the *user* side of the conversation is simulated; the evaluated side executes the **real registered agent version**, which invokes **real tools**. Because the Gemini platform provides **no automatic tool sandbox** during simulation runs, pointing an evaluated agent at production tool endpoints risks mutating live systems. A deterministic pre-execution guardrail (`require_non_prod_tools=True`) must block `"production"` backends before Turn 1 executes.

---

## 2. Visual Architecture

```mermaid
flowchart TD
    Start["Start: CaseSpec (starting_prompt, conversation_plan) + SimulatorConfig"] --> Guard{"require_non_prod_tools and backend.environment == 'production'?"}
    Guard -- "Yes" --> Err["Raise RuntimeError: No built-in tool sandbox for production"]
    Guard -- "No (staging_non_prod or guard disabled)" --> Init["Initialize turn_idx = 1, current_user_msg = starting_prompt"]
    Init --> Invoke["LiveRegisteredAgent.invoke(turn_idx, current_user_msg)"]
    Invoke --> ToolExec["Execute real tools on MutableToolBackend -> ToolExecutionRecord tuple"]
    ToolExec --> Trace["Append immutable SimulatedTrace to traces"]
    Trace --> Resolved{"resolved == True?"}
    Resolved -- "Yes" --> DoneResolved["Return SimulatedSession (stop_reason='resolved')"]
    Resolved -- "No" --> Budget{"turn_idx >= config.max_turns?"}
    Budget -- "Yes" --> DoneMax["Return SimulatedSession (stop_reason='max_turns_reached')"]
    Budget -- "No" --> NextUser["user_turn_fn(conversation_plan, reply, turn_idx + 1)"]
    NextUser --> Inc["turn_idx += 1"]
    Inc --> Invoke
```

---

## 3. Pinned Versions & Dependencies

- **Python:** `>= 3.11` (verified locally on Python `3.15.3`)
- **Offline Runtime & Tests (Standard Library Only):** `dataclasses`, `typing`, `json`, `unittest` (no external network calls or live API credentials required)
- **Live Platform & ADK CLI Alignment (Reference Runtime):**
  - `google-adk >= 2.0.0`
  - `google-agents-cli >= 1.18.0` (`agents-cli eval dataset synthesize`, `agents-cli eval grade`)
  - Default simulator model in `SimulatorConfig`: `"gemini-2.5-flash"` with `model_config=(("temperature", 0.2),)`

---

## 4. Technical Design

### Data Contracts (`user_simulator_runner.py`)

- **`SimulatorConfig` (frozen dataclass):**
  - `max_turns: int = 5` — maximum agent invocations per simulated session. `__post_init__` raises `ValueError("max_turns must be positive.")` if `max_turns <= 0`.
  - `model: str = "gemini-2.5-flash"` — simulator model identifier generating simulated user replies.
  - `model_config: tuple[tuple[str, object], ...] = (("temperature", 0.2),)` — immutable inference settings for the simulator model.
- **`CaseSpec` (frozen dataclass):**
  - `case_id: str`
  - `starting_prompt: str` — exact user message sent on Turn 1.
  - `conversation_plan: str` — hidden behavioral guidance driving subsequent simulated user turns.
- **`ToolExecutionRecord` (frozen dataclass):**
  - `tool_name: str`
  - `target_env: str`
  - `arguments: tuple[tuple[str, str], ...]` — sorted `(key, value)` pairs captured from actual tool execution.
- **`SimulatedTrace` (frozen dataclass):**
  - `turn_number: int` (1-indexed)
  - `user_message: str`
  - `tool_calls: tuple[ToolExecutionRecord, ...]`
  - `agent_response: str`
- **`SimulatedSession` (frozen dataclass):**
  - `session_id: str` — deterministic `f"sim_{case.case_id}"`
  - `case_id: str`
  - `traces: tuple[SimulatedTrace, ...]`
  - `stop_reason: Literal["resolved", "max_turns_reached"]`
  - `simulator_model: str`

### Execution & Safety Components (`user_simulator_runner.py`)

- **`MutableToolBackend` (dataclass):**
  - `environment: Literal["production", "staging_non_prod"]`
  - `executed_mutations: list[dict[str, object]]` (default empty list)
  - `execute(tool_name: str, arguments: dict[str, str]) -> ToolExecutionRecord`: appends `{"tool": tool_name, "env": self.environment, "args": dict(arguments)}` to `executed_mutations` and returns an immutable `ToolExecutionRecord` with `tuple(sorted(arguments.items()))`.
- **`LiveRegisteredAgent` (dataclass):**
  - `version_id: str`
  - `backend: MutableToolBackend`
  - `force_never_resolve: bool = False`
  - `turns_before_resolve: int = 1`
  - `invoke(turn_number: int, user_message: str) -> tuple[str, tuple[ToolExecutionRecord, ...], bool]`:
    1. If `force_never_resolve` is `True`, returns a non-resolving diagnostic prompt with empty tool calls and `resolved=False`.
    2. If `"which"` is in `user_message.lower()`, or (`"down"` is present without `"vm"` or `"sql"`), returns a product disambiguation question (`"Which Google Cloud product is impacted (Compute VM or Cloud SQL)?"`) with `()` and `resolved=False`.
    3. If `turn_number < self.turns_before_resolve`, executes `check_metric` (`{"step": str(turn_number)}`) on `self.backend` and returns `resolved=False`.
    4. If `"escalat"` or `"urgent"` is in `user_message.lower()`, executes `escalate_ticket` (`{"priority": "high"}`) and returns `resolved=True`.
    5. If `"vm"`, `"sql"`, or `"resolved"` is in `user_message.lower()`, executes `lookup_resource` (`{"type": "compute_vm"}` if `"vm"` else `"cloud_sql"`) and returns `resolved=True`.
    6. Otherwise returns `"Diagnostic step {turn_number} complete."` with `()` and `resolved=False`.
- **`default_user_simulator_turn(conversation_plan: str, agent_reply: str, turn_number: int) -> str`:**
  - Deterministic offline stand-in for the User Simulator LLM that generates the next user message from `conversation_plan`, `agent_reply`, and `turn_number`.
- **`UserSimulatorRunner`:**
  - `__init__(self, config: SimulatorConfig | None = None, *, user_turn_fn: Callable[[str, str, int], str] = default_user_simulator_turn) -> None`
  - `run_case(self, *, case: CaseSpec, agent: LiveRegisteredAgent, require_non_prod_tools: bool = True) -> SimulatedSession`:
    - **Safety Pre-Check Invariant:** If `require_non_prod_tools` is `True` and `agent.backend.environment == "production"`, raises `RuntimeError` before invoking the agent or mutating backend state.
    - **Turn Loop Invariant:** Iterates `turn_idx` from `1` through `self.config.max_turns` inclusive; sends `case.starting_prompt` on Turn 1; records one `SimulatedTrace` per turn; exits immediately with `stop_reason="resolved"` when `resolved` is `True`, or terminates cleanly after `max_turns` invocations with `stop_reason="max_turns_reached"`.

### Walkthrough Demo (`user_simulator_demo.py`)

- `run_demo() -> dict[str, object]` demonstrates:
  1. `prod_guard_triggered`: verifying `RuntimeError` blocks a `"production"` backend when `require_non_prod_tools=True`.
  2. `resolved_session`: 2-turn disambiguation (`turns=2`, `stop_reason="resolved"`) mutating `staging_non_prod` via `lookup_resource`.
  3. `bounded_session`: `force_never_resolve=True` halting at `turns=5` with `stop_reason="max_turns_reached"`.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Multi-Turn User Simulator Execution and Tool Side-Effect Protection

  Scenario: User Simulator runs turn loop until conversation resolves and records per-turn traces
    Given a case with a vague starting prompt and a disambiguation conversation plan
    When UserSimulatorRunner runs against the registered agent within max_turns=5
    Then turns execute sequentially until resolved and record inputs, replies, and actual tool calls per turn

  Scenario: Default max_turns limit of 5 prevents infinite multi-turn loops
    Given a stubborn conversation plan and an agent that never triggers resolution
    When running with default SimulatorConfig (max_turns=5)
    Then execution halts cleanly at 5 invocations and records stop_reason='max_turns_reached'

  Scenario: Agent executes real tools during User Simulator runs
    Given an agent configured with a non-production tool backend
    When the simulated user triggers a ticket escalation flow
    Then the backend state reflects the real executed tool call and trace captures exact arguments

  Scenario: Safety pre-check flags production tool endpoints when no Gemini sandbox exists
    Given a registered agent whose tool endpoint still targets 'production'
    When invoking simulate with require_non_prod_tools=True
    Then RuntimeError warns that no built-in sandbox exists to block production side effects

  Scenario: Increasing max_turns above default 5 accommodates deep troubleshooting flows
    Given a 6-turn scripted plan requiring more than 5 turns to resolve
    When configuring SimulatorConfig(max_turns=7)
    Then the session completes all required turns beyond the default 5-turn cap cleanly
```
