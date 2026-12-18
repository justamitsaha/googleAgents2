# ADK Tools, Context, State & Interceptors Specification

## 1. Background
- **Purpose**: Implement `ToolContext` injection (hidden from model schemas), app-trusted state authorization, flow actions (`transfer_to_agent`, `escalate`, `skip_summarization`), artifacts, prefixed session state (`session`, `user:`, `app:`, `temp:`), `{key}` / `{key?}` instruction templates, shared state-key contracts, 6-checkpoint agent callbacks, and runner-level `BasePlugin` precedence.

## 2. Callback & Plugin Interception Flow

```mermaid
flowchart LR
    REQ["User Message"] --> PB_A["Plugin before_agent"]
    PB_A -->|"None"| AB_A["Agent before_agent"]
    PB_A -.->|"Non-None short-circuits"| END_RUN["Return synthetic result"]
    AB_A -->|"None"| PB_M["Plugin before_model"]
    PB_M -->|"None"| AB_M["Agent before_model"]
    AB_M -->|"None"| LLM["Model Call ({key}/{key?} rendered)"]
    LLM --> PB_T["Plugin before_tool"]
    PB_T -->|"None"| AB_T["Agent before_tool"]
    AB_T -->|"None"| TOOL["Tool(args, ToolContext) -> state delta + artifacts"]
```

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for `ToolContext`, state deltas, and callback/plugin hooks |
| `google-adk` (Concepts) | `2.16.0` (modeled offline in `adk_context_runtime.py`) | `ToolContext`, `BasePlugin`, 6 agent callbacks, prefixed state |
| State Key Contract | `state_keys.py` | Shared constants for session, `user:`, `app:`, and `temp:` keys |

## 4. Technical Design

### Context, State & Interceptor Contracts (`adk_context_runtime.py` & `state_keys.py`)
1. **`ToolContext` & `build_tool_schema(fn)`:**
   - `build_tool_schema` inspects function signatures/docstrings while excluding `tool_context: ToolContext` from model-visible `parameters` and `required`.
   - `ToolContext` exposes `state` (`ManagedStateView`), `actions` (`transfer_to_agent`, `escalate`, `skip_summarization`), artifacts (`save_artifact`, `load_artifact`), and auth (`request_credential`, `get_auth_response`).
2. **`StateStore` & `render_instruction(template, state)`:**
   - Routes deltas by prefix on `commit_invocation()`: unprefixed → session, `user:` → user, `app:` → app, and discards `temp:` when the invocation finishes.
   - `render_instruction()` substitutes `{key}` (raises `KeyError` if absent) and `{key?}` (resolves to `""` if absent).
3. **`GuardedAgent`, `BasePlugin` & `GuardedRunner`:**
   - `GuardedAgent` provides the 6 before/after callbacks (`agent`, `model`, `tool`); returning non-`None` short-circuits the step.
   - `BasePlugin` instances run *before* agent callbacks (skipping the agent callback on non-`None`) and persist instance state across all sessions.

## 5. Gherkin Scenarios

```gherkin
Feature: ADK Tools, ToolContext, State Scopes, Callbacks, and Plugins

  Scenario: ToolContext is injected at runtime and omitted from model tool schemas
    Given a tool function fetch_account(account_id: str, tool_context: ToolContext)
    When generating the JSON tool schema for the model
    Then account_id appears in parameters
    And tool_context is excluded from parameters and required fields

  Scenario: ToolContext enforces app-trusted state authorization, actions, and artifacts
    Given session state with session_user_id = "ACC-100" set by the application
    When fetch_account is called for "ACC-999"
    Then access is denied
    And calling fetch_account for "ACC-100" succeeds, stores a large statement artifact, and can set actions

  Scenario: State prefixes enforce lifetime and instruction templates substitute {key} and {key?}
    Given state values for session, user:name, app:tier, and temp:trace_id
    When rendering "Helping {user:name} ({user:language?}) on tier {app:tier}"
    Then missing optional {user:language?} resolves to empty string while {user:name} and {app:tier} populate
    And temp:trace_id clears automatically when the invocation finishes

  Scenario: before_model_callback short-circuits RESTRICTED prompts
    Given an agent with before_model_callback = block_restricted
    When a user submits a prompt containing "RESTRICTED"
    Then the model is not called and the callback's LlmResponse is returned directly

  Scenario: BasePlugin runs before agent callbacks and accumulates instance state across runs
    Given a LoggingPlugin registered on the runner alongside agent callbacks
    When two invocations execute
    Then plugin before_tool_callback runs before agent before_tool_callback
    And plugin instance counters accumulate across both runs
```
