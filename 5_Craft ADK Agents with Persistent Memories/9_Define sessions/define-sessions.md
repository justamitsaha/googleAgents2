# Define Sessions

## Purpose of This Document

When building conversational agents, developers often confuse **conversation history** with **working state**—or test everything in a single long-running local process and get surprised when stateless production containers forget earlier turns on the next HTTP request.

**The purpose of this document** is to define what an ADK **Session** is (`events[]` + `state{}`), explain how sessions isolate conversations per `user_id` and survive stateless worker restarts via external storage, and trace how stored session events project directly into Gemini's `{role, parts}` **`contents`** list for multi-turn replay—demonstrated offline in this folder.

### What This Document Covers
1. **Session Boundaries & Two Core Components**: Multi-session isolation, append-only `events` (`user_input`, `tool_call`, `tool_output`, `agent_response`), and mutable `state` scratchpads.
2. **Stateless Runtimes & Persistence Backends**: Why production workers must hydrate and save sessions externally (`InMemory` vs. persistent DB / Gemini Sessions).
3. **Gemini API `contents` Structure & Full-History Replay**: Mapping session events into `{role, parts}` payloads for `generate_content`.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`session_model.py`](session_model.py), [`session_lifecycle_demo.py`](session_lifecycle_demo.py), and [`tests/test_session_model.py`](tests/test_session_model.py).
5. **Local Verification**: Running the offline test suite and worker-restart demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for designing stateless, persistent session handling.

---

## 1. Sessions: Boundaries, Events & Working State

### Session Boundaries & Isolation
A **Session** is a self-contained record capturing immediate dialogue history and working memory for **one continuous conversation**, scoped to a specific `user_id`. A single user can own many concurrent or historical sessions (such as `"sess-france"` and `"sess-shop"`); each session acts as an independent, disconnected log.

### Two Core Components Inside Every Session
1. **Events (`events[]` — Append-Only Chronological History):**
   Turn-by-turn records capturing everything that occurred in the conversation:
   - **User input messages** (`user_input`)
   - **Agent responses** (`agent_response`)
   - **Tool calls** (`tool_call` — the agent's decision to invoke an external tool/API)
   - **Tool outputs** (`tool_output` — returned data fed back for subsequent reasoning)
2. **State (`state{}` — Mutable Working Memory / Scratchpad):**
   Structured key-value data scoped to the active conversation (such as items in a shopping `"cart"`) that agent or tool logic updates directly as execution progresses.

---

## 2. Stateless Runtimes & Persistence Backends

In production (Cloud Run, Agent Runtime, serverless workers), execution containers retain **nothing in RAM** after completing a request—the next user message may hit a brand-new container instance. Therefore, every turn must hydrate the session from external storage at the start of the request and persist updated events and state at the end:
- **Development (`InMemorySessionStore`):** Fast and ephemeral inside a single local process, but loses everything if the process restarts.
- **Production (Persistent DB / Gemini Platform Sessions):** Durable backend storage ensuring any stateless worker can resume any session seamlessly.

---

## 3. Gemini API `contents` Structure & Full-History Replay

```mermaid
sequenceDiagram
    participant U as User
    participant R as Stateless Agent Runner
    participant S as SessionStore (InMemory / Persistent)
    participant G as Gemini API (generate_content)

    U->>R: Turn request (user_id, session_id, message)
    R->>S: load_session(session_id)
    S-->>R: Session (events[], state{})
    R->>R: Append user event & build full contents[] ({role, parts})
    R->>G: generate_content(model="gemini-2.5-flash", contents=contents)
    G-->>R: Response / tool call decision
    R->>R: Append tool_call / tool_output / agent_response & mutate state{}
    R->>S: save_session(Session)
    R-->>U: Agent reply
```

Stored session events project directly into Gemini's **`contents`** list, where every item uses two fields:
- **`role`:** Speaker identifier (`"user"` or `"model"`).
- **`parts`:** Non-empty list of structured payloads (`{"text": ...}`, images, function calls, or function responses).

Because model endpoints are stateless, every turn replays the **entire accumulated `contents` list** to `client.models.generate_content(model="gemini-2.5-flash", contents=contents)`:

```python
contents = [
    {"role": "user", "parts": [{"text": "What is the capital of France?"}]},
    {"role": "model", "parts": [{"text": "The capital of France is Paris."}]},
]
```

**Per-turn execution loop:** `load_session` (`events` + `state`) → append new user event → project events to `contents` → invoke `generate_content` → append tool/model events & mutate `state` → `save_session`.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models sessions, `contents` projection, and stateless worker restarts offline:

1. **Session Model & Replay Runner ([`session_model.py`](session_model.py)):**
   - `SessionEvent` validates `event_type` (`{"user_input", "agent_response", "tool_call", "tool_output"}`), `role` (`{"user", "model"}`), and non-empty `parts`, exposing `to_gemini_content()`.
   - `Session` isolates `events` and `state` per `(session_id, user_id)` and renders full history via `to_gemini_contents()`.
   - `InMemorySessionStore` (ephemeral, returns detached copies) vs. `JsonFileSessionStore` (durable JSON persistence surviving worker restarts).
   - `StatelessAgentRunner.run_turn()` holds zero in-memory state between turns: loads session, appends `user_input` (plus `tool_call` / `tool_output` and `state["cart"]` mutations on `"add ..."`), calls `MockGeminiClient.models.generate_content()`, appends `agent_response`, and saves back to the store.
2. **Worker-Restart & Isolation Demo ([`session_lifecycle_demo.py`](session_lifecycle_demo.py)):**
   - Worker 1 runs Turn 1 of `"sess-france"` using `JsonFileSessionStore` and exits; Worker 2 boots fresh against the same file, replays Turn 1 + Turn 2 (`sent_contents_count: 3`), and updates an isolated `"sess-shop"` cart without leaking state into `"sess-france"`—contrasted against `InMemorySessionStore` losing sessions across instances.
3. **1-to-1 Gherkin Verification ([`tests/test_session_model.py`](tests/test_session_model.py) & [`specs/session-model.md`](specs/session-model.md)):**
   - Validates per-session isolation, chronological 4-type event logging + `cart` state mutation, full `{role, parts}` history replay, cross-worker `JsonFileSessionStore` durability vs. `InMemorySessionStore` loss, and strict error handling for missing sessions (`KeyError`) or invalid roles (`ValueError`).

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and stateless-worker demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the session lifecycle demo:** `python session_lifecycle_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When designing session handling for a new agent service from scratch:

1. **Keep `events` append-only and `state` structured:** Never store application variables (like shopping carts or active filters) solely inside prose messages—store them in `session.state` alongside chronological `events`.
2. **Validate Gemini `contents` boundaries upfront:** Enforce `role in {"user", "model"}` and non-empty `parts` before sending payloads to `generate_content`.
3. **Design runners to be 100% stateless:** Never cache active conversations in Python module globals; always load at turn start and save at turn end through a `SessionStore` interface.
4. **Test worker restarts explicitly:** Write a unit test where Runner 1 writes Turn 1, gets discarded, and a fresh Runner 2 hydrates Turn 2 from persistent storage.
