# Spec: Session State Scratchpad & Scoped Updates

## Architecture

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

## Scenarios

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
