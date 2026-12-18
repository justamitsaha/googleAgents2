# Spec: Session State Scratchpad & Scoped Updates

## 1. Background ("Why")

Stateless LLM prompts force an agent to re-discover user preferences, workflow progress, and intermediate findings on every turn—wasting tokens and inviting drift. ADK solves this by giving each conversation a structured key-value scratchpad (`session.state`) backed by deterministic scope routing and an append-only event log.

Three architectural principles keep state predictable and safe:
- **Explicit persistence via events:** Direct in-memory dictionary edits are fragile and invisible to history/storage. Every durable mutation must flow through `session_service.append_event()` with an `EventActions.state_delta` payload so session state stays synchronized with the audit trail.
- **Deterministic scope boundaries by key prefix:** Prefixing keys (`(none)`, `user:`, `app:`, `temp:`) enforces isolation without runtime heuristics—preventing one user's settings or transient per-turn scratch values from leaking across sessions or users.
- **Template safety before model invocation:** Interpolating `{key}` placeholders in agent instructions deterministically fails fast with `KeyError` if required state keys are absent, catching broken workflows before spending LLM calls.

## 2. Visual Architecture

```mermaid
flowchart TB
    subgraph UpdatePaths[Three State Mutation Paths]
        M1[1. LlmAgent output_key]
        M2[2. EventActions state_delta]
        M3[3. CallbackContext / ToolContext .state]
    end
    M1 --> EV[Event + append_event]
    M2 --> EV
    M3 --> EV
    EV --> Router{Key Prefix Scope}
    Router -->|no prefix| Sess[(Session State)]
    Router -->|user:| User[(User State — cross-session)]
    Router -->|app:| App[(App State — cross-user)]
    Router -->|temp:| Drop[Discarded after turn]
    Sess & User & App -->|"{key}" template render| Prompt[LlmAgent Instruction]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `asyncio`, `dataclasses`, `re`, `json`, `unittest`)
- **Target ADK Model Identifier:** `model="gemini-flash-latest"` (referenced in `LlmAgent`)
- **Scope Prefix Contract:** `(none)` (session-local), `user:` (cross-session per `(app_name, user_id)`), `app:` (cross-user per `app_name`), `temp:` (invocation-only, stripped in `_apply_delta` during `append_event`)

## 4. Technical Design

| Component | Role | Key Methods / Fields |
| :--- | :--- | :--- |
| `EventActions` & `Event` | Event payload carrying state changes | `state_delta: dict[str, Any]`, `invocation_id`, `author`, `content` |
| `Session` | In-memory view of state & event history | `id`, `app_name`, `user_id`, `state`, `events` |
| `StateAwareSessionService` | Scoped storage & event-driven persistence | `create_session()`, `get_session()`, `append_event()`, `_compose_state()`, `_apply_delta()` |
| `TrackedState` | Mutable state proxy inside contexts | Records mutations in `state_delta` for `on_before_agent_call`, tools, and `on_after_agent_call` |
| `CallbackContext` / `ToolContext` | Safe mutation contexts for callbacks/tools | Exposes `.state` backed by `TrackedState` |
| `LlmAgent` | Prompt templating & invocation lifecycle | `instruction`, `output_key`, `tools`, `render_instruction()`, `run_invocation()` |

**Invocation Flow & Persistence Rule:**
1. `LlmAgent.run_invocation()` wraps session state in `TrackedState` so `on_before_agent_call` callbacks, tools (`ToolContext`), and `on_after_agent_call` callbacks share reads and writes (including `temp:` keys) within the active invocation.
2. `render_instruction()` substitutes `{key}` placeholders (`_TEMPLATE_VAR_RE = re.compile(r"\{([a-zA-Z0-9_:]+)\}")`) from the live invocation state and raises `KeyError` if any referenced key is missing.
3. If `output_key` is set on `LlmAgent`, the agent's final response is written into `state_delta[output_key]`.
4. `StateAwareSessionService.append_event()` commits the `Event`, applies non-`temp:` keys into session, `user:`, or `app:` storage (`_apply_delta()`), drops `temp:` keys, and recomposes `session.state` (`app:` -> `user:` -> session local).

## 5. Gherkin Scenarios

```gherkin
Feature: Session State Scratchpad, Scopes, and Update Mechanisms

  Scenario: Rendering {key} placeholders from session state into LlmAgent instructions
    Given an LlmAgent with instruction "Write a short story about a cat, focusing on the theme: {topic}."
    And a Session initialized with state {"topic": "space exploration"}
    When rendering the agent instruction for that Session
    Then "{topic}" is replaced with "space exploration"
    And missing template keys raise a KeyError

  Scenario: Writing final agent text via output_key
    Given an LlmAgent "Greeter" configured with output_key="last_greeting"
    When the agent runs against a Session via append_event
    Then persisted session.state["last_greeting"] stores the agent's final response

  Scenario: Applying multi-key state_delta via EventActions while discarding temp keys
    Given a Session initialized with {"user:login_count": 0, "task_status": "idle"}
    When an Event with EventActions(state_delta={"task_status": "active", "user:login_count": 1, "user:last_login_ts": 100.0, "temp:validation_needed": True}) is passed to append_event
    Then get_session returns task_status="active", user:login_count=1, and user:last_login_ts=100.0
    And "temp:validation_needed" is NOT present in persisted session.state

  Scenario: Sharing user and app prefixes across session and user boundaries
    Given "user2" sets "user:theme" to "dark" and "app:version" to "2.0" in "session-a"
    When "user2" starts "session-b" in the same app
    Then "session-b" inherits "user:theme" = "dark" and "app:version" = "2.0" without inheriting "session-a" unprefixed keys
    When "user3" starts "session-c" in the same app
    Then "session-c" inherits "app:version" = "2.0" but NOT "user:theme"

  Scenario: Updating state via CallbackContext and ToolContext with invocation-local temp visibility
    Given an agent with on_before_agent_call modifying callback_context.state and a tool modifying tool_context.state
    When an invocation runs through the callback, tool, and final append_event commit
    Then within the same invocation the tool can read "temp:" values written by the callback
    And persisted session state keeps "user_action_count" while dropping "temp:" keys
```
