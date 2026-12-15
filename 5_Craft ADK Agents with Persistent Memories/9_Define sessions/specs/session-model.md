# Spec: Session Events, Working State, and Stateless Replay

## Architecture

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

## Scenarios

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
