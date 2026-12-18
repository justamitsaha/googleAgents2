# Spec: Session Events, Working State, and Stateless Replay

## 1. Background
- **Purpose**: Define an ADK **Session** (`events[]` chronological log + `state{}` mutable working memory scoped to `user_id`), show how stored events project into Gemini's `{role, parts}` `contents` list for full-history replay, and demonstrate why stateless production workers require external persistent stores (`JsonFileSessionStore` / managed Sessions) instead of process-local memory (`InMemorySessionStore`).

## 2. Visual Architecture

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

## 3. Pinned Versions
| Component / Contract | Value / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for session model and replay simulation |
| Gemini Model | `gemini-2.5-flash` | Target model for `client.models.generate_content(...)` |
| Event & Role Constraints | `VALID_GEMINI_ROLES = {"user", "model"}`, `VALID_EVENT_TYPES = {"user_input", "agent_response", "tool_call", "tool_output"}` | Enforced in `SessionEvent.__post_init__` |

## 4. Technical Design

### Session & Replay Contracts (`session_model.py`)
1. **`SessionEvent` & `Session`:**
   - `SessionEvent` validates `event_type`, `role` (`"user"` or `"model"`), and non-empty `parts`, projecting to `{"role": ..., "parts": ...}`.
   - `Session` isolates `events` and mutable `state` per `session_id` and `user_id`, rendering `to_gemini_contents()`.
2. **`SessionStore` Implementations (`InMemorySessionStore` vs. `JsonFileSessionStore`):**
   - `InMemorySessionStore` simulates ephemeral single-process dev storage (detached copies on load/save; lost across instances).
   - `JsonFileSessionStore` simulates durable database/managed Sessions surviving worker restarts.
3. **`StatelessAgentRunner`:** Loads session from store, appends `user_input` (plus `tool_call` / `tool_output` and `state["cart"]` updates on `"add "` commands), sends full `to_gemini_contents()` to `MockGeminiClient.models.generate_content()`, appends `agent_response`, and persists back via `save_session()`.

## 5. Gherkin Scenarios

```gherkin
Feature: Session Events, Working State, and Stateless Replay

  Scenario: Isolating multiple sessions for the same user
    Given a user "user-1" creates session "sess-a" and session "sess-b"
    When events and state keys are recorded in "sess-a"
    Then "sess-b" contains zero events and an empty state dictionary

  Scenario: Logging all event kinds and mutating working memory state
    Given an active session "sess-cart" for "user-1"
    When the agent processes a shopping cart addition ("espresso-beans") with a tool call
    Then events record user_input, tool_call, tool_output, and agent_response in chronological order
    And the session state updates "cart" to include "espresso-beans"

  Scenario: Rendering Gemini contents with role/parts and sending full history per turn
    Given a multi-turn session where turn 1 asked "What is the capital of France?" and received "The capital of France is Paris."
    When turn 2 submits "And its population?"
    Then the Gemini client receives a contents list containing both turn 1 and turn 2 entries
    And every entry uses role in {"user", "model"} with non-empty parts

  Scenario: Maintaining continuity across stateless runner restarts via persistent storage
    Given worker 1 uses a persistent JsonFileSessionStore and completes turn 1 of "sess-persist"
    When worker 1 terminates and a fresh stateless worker 2 loads "sess-persist" from the same store path
    Then worker 2 sees turn 1 events and mutated state and continues turn 2 cleanly
    Whereas an InMemorySessionStore loses state across separate store instances

  Scenario: Rejecting invalid event roles or unknown sessions
    Given a session store without "missing-session"
    When load_session or append_event targets "missing-session"
    Then a KeyError is raised
    When creating a SessionEvent with an unsupported role
    Then a ValueError is raised
```
