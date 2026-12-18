# ADK Tools, Context, and State

## Purpose of This Document

Once an ADK agent has basic tools, three real-world challenges appear immediately: how to enforce authorization without trusting LLM-supplied arguments, how to share state cleanly across agents without corrupting persistence or overflowing the prompt window, and how to add guardrails or logging without rewriting every agent and tool.

**The purpose of this document** is to explain how ADK solves all three through **`ToolContext`** (runtime injection invisible to the LLM), **prefixed session state** (`session`, `user:`, `app:`, `temp:`), **agent-level callbacks** (6 checkpoints), and **runner-level `BasePlugin` interceptors**—demonstrated offline in this folder's customer-support implementation.

### What This Document Covers
1. **Tool Schema Quality & `ToolContext` Injection**: How ADK builds schemas and why `ToolContext` powers trusted authorization, flow actions, artifacts, and auth.
2. **Session State Prefixes, Templates & Coordination**: Scopes, `{key}` vs. `{key?}` templates, safe delta writes, and shared `state_keys.py` contracts.
3. **Callbacks vs. `BasePlugin` Interceptors**: The 6 agent checkpoints, short-circuit return rules, plugin precedence, and the plugin-lifetime gotcha.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`state_keys.py`](state_keys.py), [`adk_context_runtime.py`](adk_context_runtime.py), [`support_context_demo.py`](support_context_demo.py), and [`tests/test_tools_context_state.py`](tests/test_tools_context_state.py).
5. **Local Verification**: Running the offline test suite and support-context demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for structuring ADK state, tools, and guardrails cleanly.

---

## 1. ADK Tools & `ToolContext`

### Writing High-Quality Tool Schemas
ADK inspects each Python function in `tools=[...]` to build the JSON schema sent to the model:
- **Function name:** Be specific and descriptive (`lookup_account`, not `get_data`).
- **Docstring:** The model's primary guide—document purpose, parameters, and return/error shapes (e.g., `{'error': str}`). **Never document `ToolContext`** in the docstring since the model never sees or passes it.
- **Type hints:** Annotate every parameter and return type for strict schemas.
- **Explicit sequencing:** State multi-tool dependencies clearly in `instruction`—models do not automatically infer required call ordering.
- **External tools:** MCP and OpenAPI tools plug into the same `tools` list.

### What `ToolContext` Unlocks at Runtime
Add `tool_context: ToolContext` to a tool's parameter list; ADK injects it automatically at runtime while **hiding it from the model-visible schema**. It provides four capabilities:

1. **Trusted State Access (`tool_context.state`):** Read and write session state. Because the application (not the LLM) populates keys like `session_user_id`, tools can enforce authorization deterministically—comparing the LLM-requested `account_id` against `tool_context.state["session_user_id"]` so prompt injections cannot forge permissions.
2. **Flow Control (`tool_context.actions`):**
   - `transfer_to_agent = "agent_name"` → hand off execution to another agent.
   - `escalate = True` → pass control up to a parent agent.
   - `skip_summarization = True` → return raw tool output directly without summarizing.
3. **Artifacts (`save_artifact` / `load_artifact`):** Offload large binary or text payloads (like 1,200-line ledger statements) outside state and return values so they never bloat the LLM's context window.
4. **Authentication:** `request_credential(auth_config)` and `get_auth_response()` for authenticated external APIs.

---

## 2. Session State Prefixes & Multi-Agent Coordination

Session state acts as a serializable key-value scratchpad shared across agents, tools, and callbacks. Prefixes define **scope** and **lifetime**:

| Prefix | Scope | Lifetime |
|---|---|---|
| *(none)* | Session | Current conversation only |
| `user:` | User | Across all sessions for that user (preferences, profile) |
| `app:` | Application | Shared across all users (global config, tier, templates) |
| `temp:` | Invocation | Shared across sub-agents during one invocation; **cleared automatically when it ends** |

### Reading State Safely in `instruction`
Reference state keys with `{key}` (required) or `{key?}` (optional—resolves cleanly if missing):

```python
instruction = "You're helping {user:name}. Their preferred language is {user:language?}."
```

### Writing State Safely & Defining a Shared Contract
- **Do:** Write via an agent's `output_key`, `tool_context.state`, or `callback_context.state` so ADK records state deltas properly for `InMemorySessionService`, `DatabaseSessionService`, and `VertexAiSessionService`.
- **Don't:** Mutate `session.state` directly outside managed contexts—that bypasses delta tracking, breaking persistence and parallel safety.
- **Shared constants module:** Store key names, prefixes, and shapes in one shared module (like [`state_keys.py`](state_keys.py)) so renaming a key never silently breaks downstream `SequentialAgent` or `ParallelAgent` consumers.

---

## 3. Callbacks & Runner-Level Plugins (`BasePlugin`)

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

Both callbacks and plugins intercept execution cleanly without altering agent or tool code, using one universal **return rule**:
- Return **`None`** to let execution proceed normally.
- Return a **non-`None` value** to **short-circuit** the step and use that returned object as the result.

### Agent-Level Callbacks (6 Checkpoints)
Registered per `Agent` as three before/after pairs:
- **Agent:** `before_agent_callback` / `after_agent_callback` (access checks, output enhancement)
- **Model:** `before_model_callback` / `after_model_callback` (input guardrails, prompt edits, response filtering)
- **Tool:** `before_tool_callback` / `after_tool_callback` (argument checks, output transforms)

### Runner-Level Plugins (`BasePlugin`)
Passed via `Runner(..., plugins=[...])`, plugins apply globally across every agent, model, and tool managed by that runner:
- **Strict precedence:** Plugin callbacks run **before** agent-level callbacks; if a plugin returns non-`None`, the agent-level callback is skipped too.
- **Extra lifecycle hooks:** Plugins can also intercept incoming user messages (`on_user_message`), run start, and model/tool errors (`on_error`—returning a synthetic fallback or `None` to re-raise/retry).
- **When to use which:** Use **callbacks** for single-agent business logic; use **plugins** for cross-cutting concerns (logging, global guardrails, metrics, caching).
- **Lifetime gotcha:** Plugins initialize **once per application**—instance attributes (like `total_tool_calls`) persist across *all* sessions and users, not per session.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder implements all four concepts in runnable offline Python:

1. **Shared Key Contract ([`state_keys.py`](state_keys.py)):**
   - Centralizes `SESSION_USER_ID`, `BILLING_RESPONSE`, `USER_NAME`, `USER_LANGUAGE`, `APP_TIER`, `TEMP_TRACE_ID`, and `TEMP_STATEMENT_SIZE`.
2. **Runtime Engine ([`adk_context_runtime.py`](adk_context_runtime.py)):**
   - `build_tool_schema()` automatically omits `tool_context: ToolContext` from model-visible `parameters` and `required`.
   - `StateStore` isolates `app:`, `user:`, unprefixed session state, and discards `temp:` keys at `commit_invocation()`.
   - `render_instruction()` substitutes `{key}` (raising `KeyError` if absent) and `{key?}` (resolving to `""` if absent).
   - `GuardedRunner` executes `BasePlugin` hooks before `GuardedAgent` callbacks at every checkpoint.
3. **Customer Support Demo ([`support_context_demo.py`](support_context_demo.py)):**
   - `fetch_account(account_id, tool_context)` rejects mismatched accounts using app-trusted `session_user_id`, saves large ledger bytes as an artifact (`ACC-100-statement.bin`), writes `temp:statement_size`, and sets `skip_summarization = True`.
   - `block_restricted` (`before_model_callback`) short-circuits `"RESTRICTED"` prompts before the model runs, while `LoggingPlugin` accumulates `total_tool_calls` across invocations.
4. **1-to-1 Gherkin Verification ([`tests/test_tools_context_state.py`](tests/test_tools_context_state.py) & [`specs/tools-context-state.md`](specs/tools-context-state.md)):**
   - Validates `ToolContext` schema exclusion, trusted authorization + artifacts + actions, prefix lifetimes + `{key?}` templates, `before_model_callback` short-circuiting, and plugin precedence + cross-run counters.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and context demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the customer-support context demo:** `python support_context_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When building multi-tool or multi-agent ADK systems from scratch, adopt these five practices early:

1. **Create `state_keys.py` on day one:** Never scatter raw state strings across agents and tools—define every key with its proper scope prefix (`user:`, `app:`, `temp:`, or unprefixed session) in one module.
2. **Enforce authorization via `ToolContext` + app-set state:** Put trusted identity keys in session state outside the LLM's control, and verify them inside tools before returning sensitive data.
3. **Keep heavy payloads in Artifacts:** Save large documents, binary files, or tables with `save_artifact()` instead of stuffing them into state or tool return strings.
4. **Separate agent callbacks from runner plugins:** Put agent-specific checks in `before_model_callback` / `before_tool_callback`, and move cross-cutting logging, metrics, and global safety rules into `BasePlugin` subclasses (remembering plugin state is app-wide).
5. **Test short-circuits and state deltas offline:** Write unit tests covering schema hiding, unauthorized tool arguments, `{key?}` rendering, `temp:` cleanup, and callback/plugin precedence before running live models.
