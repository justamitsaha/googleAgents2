# Session State Scratchpad & Three Ways to Update State

## Purpose of This Document

This guide explains how ADK's `session.state` scratchpad turns stateless prompt calls into stateful, multi-turn agent workflows, and why every durable state change must pass through `session_service.append_event()`. Rather than memorizing dictionary APIs in isolation, you will learn how **key-prefix scoping** (`(none)`, `user:`, `app:`, `temp:`), **`{key}` instruction templating**, and the **three official state-update mechanisms** fit together into one deterministic architecture.

## What This Document Covers

1. **Why Agents Need `session.state` (The Scratchpad):** The four practical uses of session state across multi-turn conversations.
2. **Scope Boundaries via Key Prefixes:** How ADK separates session-local, cross-session (`user:`), cross-user (`app:`), and transient (`temp:`) state.
3. **Dynamic Prompts with `{key}` Instruction Templating:** Injecting live state into `LlmAgent` instructions and failing fast on missing keys.
4. **The Golden Rule & Three Ways to Update State:** Comparing `output_key`, `EventActions.state_delta`, and `CallbackContext` / `ToolContext`.
5. **Architecture & End-to-End Walkthrough:** Tracing the code in [`state_scratchpad.py`](state_scratchpad.py), [`state_update_demo.py`](state_update_demo.py), [`specs/session-state-scratchpad.md`](specs/session-state-scratchpad.md), and [`tests/test_state_scratchpad.py`](tests/test_state_scratchpad.py).
6. **Local Verification:** Running the offline `unittest` suite and JSON demo script.
7. **Applying These Principles From Scratch:** How to adopt scoped scratchpad state and event-driven mutations in any new project.

---

## 1. Why Agents Need `session.state` (The Scratchpad)

Without persistent session memory, an agent treats every user message as a blank slate. ADK gives every `Session` a key-value dictionary—`session.state`—that acts as the agent's working **scratchpad** across turns.

In practice, agents use `session.state` for four distinct jobs:
1. **Personalizing interactions:** Remembering preferences such as a user's preferred language, theme, or greeting style.
2. **Tracking task progress:** Recording workflow stage markers (`task_status = "active"`, `step_2_complete = True`) across multi-step interactions.
3. **Accumulating information:** Collecting facts, tool outputs, or list items across multiple turns before producing a final synthesis.
4. **Making informed decisions:** Checking flags or counters stored earlier in the session (or across sessions) to branch behavior deterministically.

---

## 2. Scope Boundaries via Key Prefixes

Not all state should have the same lifetime or visibility. Putting a user's global preference in a temporary per-turn scratch variable would lose it immediately; conversely, storing temporary validation flags in global app state would corrupt other users' runs.

ADK solves this deterministically using **key name prefixes**:

| Key Prefix | Scope & Visibility | Lifetime | Example Keys |
| :--- | :--- | :--- | :--- |
| *(none)* | Current session only (`app_name` + `user_id` + `session_id`) | Persists across turns in that session | `topic`, `task_status`, `last_greeting`, `user_action_count` |
| `user:` | Shared across **all sessions** belonging to the same `user_id` under `app_name` | Persists across sessions for that user | `user:login_count`, `user:last_login_ts` |
| `app:` | Shared across **all users and all sessions** under the same `app_name` | Persists globally for the application | `app:feature_flag` |
| `temp:` | Active **invocation** only (shared across callbacks and tools during a single turn) | **Discarded** once `append_event()` finishes the turn | `temp:validation_needed`, `temp:last_operation_status`, `temp:tool_verified` |

When composing `session.state` in `StateAwareSessionService._compose_state()`, layers merge in priority order (`app:` → `user:` → session-local), giving every read a unified view while keeping durable storage buckets strictly isolated.

---

## 3. Dynamic Prompts with `{key}` Instruction Templating

Static system instructions force you to copy user context into user messages manually. Instead, `LlmAgent` supports `{key}` placeholders directly inside its `instruction` string (for example, `StoryGenerator` or `StoryGreeter` configured with `"Write a short greeting around theme: {topic}."`).

Before invoking the model, `LlmAgent.render_instruction()` scans the template using `_TEMPLATE_VAR_RE = re.compile(r"\{([a-zA-Z0-9_:]+)\}")` and substitutes each placeholder from the current invocation state:
- If `session.state["topic"]` is `"moonlight"`, the rendered instruction becomes `"Write a short greeting around theme: moonlight."`.
- Both unprefixed keys (`{topic}`) and prefixed keys (`{user:tier}`, `{app:name}`) are supported.
- **Fail-fast safety:** If any referenced `{key}` is absent from state, `render_instruction()` raises a `KeyError` immediately instead of sending an incomplete prompt to the LLM.

---

## 4. The Golden Rule & Three Ways to Update State

### The Golden Rule: Always Commit Through `append_event()`
Never mutate a `Session` dictionary directly and assume persistence layers will notice. Modifying an in-memory reference bypasses the event log, skips scope routing (`user:` / `app:` / `temp:`), and diverges in database-backed `SessionService` implementations. **Every durable state mutation must be committed via `session_service.append_event()`.**

ADK provides three clean mechanisms—each designed for a different kind of update:

| Mechanism | How It Works | Best Used For | Scope Support |
| :--- | :--- | :--- | :--- |
| **1. `output_key` on `LlmAgent`** | Set `output_key="last_greeting"` on the agent; ADK captures the agent's final response text into `state_delta[output_key]` and commits it with the turn's `Event`. | Saving an LLM's final answer directly as a string without writing callback boilerplate. | Typically session-local string values (any key supported by `state_delta`). |
| **2. `EventActions.state_delta`** | Construct `Event(actions=EventActions(state_delta={...}))` and pass it to `await session_service.append_event(session, event)`. | Multi-key updates, non-string values (integers, floats, booleans), explicit `user:` / `app:` / `temp:` updates, or system events outside an LLM turn. | Full (`(none)`, `user:`, `app:`, `temp:`). |
| **3. `CallbackContext` / `ToolContext` `.state`** | Inside `on_before_agent_call`, `on_after_agent_call`, or tool functions, mutate `context.state[...]`. `TrackedState` records changes into `state_delta` so `LlmAgent.run_invocation()` commits them in a single `Event` at the end of the turn. | Dynamic runtime logic computed inside callbacks or tools, and passing `temp:` flags between a pre-call hook, a tool, and a post-call hook within one invocation. | Full within the invocation; `temp:` keys remain readable by tools/callbacks during the turn and are stripped on commit. |

---

## 5. Architecture & End-to-End Walkthrough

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

Walk through the lesson's artifacts alongside this diagram:

1. **Specification ([`specs/session-state-scratchpad.md`](specs/session-state-scratchpad.md)):** Defines the four SDD pillars—background rationale, Mermaid flow, pinned contracts (`Python >=3.11`, `model="gemini-flash-latest"`), component table, and five Gherkin acceptance scenarios.
2. **Core Implementation ([`state_scratchpad.py`](state_scratchpad.py)):**
   - `EventActions`, `Event`, and `Session` model the event-sourced state container.
   - `StateAwareSessionService` manages `_sessions`, `_user_state`, and `_app_state`, routes deltas in `_apply_delta()` (discarding `temp:` keys on commit), and merges layers in `_compose_state()`.
   - `TrackedState`, `CallbackContext`, and `ToolContext` give callbacks and tools safe read/write access during an invocation while collecting `state_delta`.
   - `LlmAgent` (`model="gemini-flash-latest"`) runs `on_before_agent_call`, tools, `render_instruction()`, optional `output_key` assignment, and `on_after_agent_call`, then commits everything via `session_service.append_event()`.
3. **Runnable Demo ([`state_update_demo.py`](state_update_demo.py)):** Exercises all three update mechanisms end-to-end:
   - *Mechanism 1:* `StoryGreeter` renders `"Write a short greeting around theme: {topic}."` and persists the result under `output_key="last_greeting"`.
   - *Mechanism 2:* `EventActions(state_delta=...)` sets `user:login_count`, `user:last_login_ts`, `task_status`, and `temp:validation_needed`; creating `session3` for the same user confirms `user:login_count` shares across sessions while `temp:validation_needed` is absent.
   - *Mechanism 3:* `_before_call` (`CallbackContext`) sets `temp:last_operation_status="prechecked"`, `_record_tool` (`ToolContext`) sees that temporary key during the same turn and sets `temp:tool_verified=True` plus `user_action_count=1`, and after `append_event()` only `user_action_count` persists.
4. **Automated Tests ([`tests/test_state_scratchpad.py`](tests/test_state_scratchpad.py)):** `StateScratchpadTests(unittest.IsolatedAsyncioTestCase)` maps 1-to-1 to the five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 6. Local Verification

Run the offline `unittest` suite and end-to-end demo script from inside this lesson directory (no network calls or API keys required):

```powershell
python -m unittest discover -s tests -v
python state_update_demo.py
```

Expected verification behavior:
- All 6 tests in `StateScratchpadTests` pass (`OK`).
- `state_update_demo.py` prints a JSON summary showing:
  - `output_key_state` and `rendered_instruction` resolved from `{topic}`
  - `temp_persisted: false` alongside persisted `user:login_count` and `task_status`
  - `cross_session_user_login_count: 1` inside a fresh session for the same user
  - `ctx_invocation_temp` containing `temp:last_operation_status` and `temp:tool_verified` mid-turn, while `ctx_persisted_state` retains only `user_action_count: 1` after commit.

---

## 7. Applying These Principles From Scratch in Any New Project

To adopt this session scratchpad and state-mutation discipline in a brand-new agent project:

1. **Standardize Key Prefixes Before Coding:** Document your namespace convention in `specs/<topic>.md`—reserve unprefixed keys for single-session scratchpad values, `user:` for per-user preferences/counters, `app:` for global settings, and `temp:` for turn-scoped coordination flags.
2. **Route Every Mutation Through an Event Log:** Wrap persistent state writes in an `Event` + `EventActions(state_delta=...)` passed to `session_service.append_event()`. Treat direct mutations outside `CallbackContext`, `ToolContext`, or `output_key` as bugs.
3. **Keep Prompts Declarative with `{key}` Placeholders:** Store dynamic variables in `session.state` and reference them with `{key}` in agent instructions rather than formatting prompt strings ad hoc; ensure missing required keys raise errors before model execution.
4. **Separate Turn-Local Scratch Flags from Durable State:** Whenever a pre-agent callback passes hints to a tool or post-agent callback within one turn, prefix those keys with `temp:` so your session storage stays clean automatically.
5. **Pair Every Scope Boundary with Offline Scenario Tests:** Write Gherkin scenarios and `unittest` cases verifying (a) `temp:` keys vanish after `append_event`, (b) `user:` keys cross sessions only for the matching user, (c) `app:` keys share across users, and (d) missing `{key}` templates fail fast.
