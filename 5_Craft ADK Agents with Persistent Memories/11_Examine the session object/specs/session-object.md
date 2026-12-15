# Spec: ADK `Session` Object & `InMemorySessionService`

## Architecture

```mermaid
classDiagram
    class InMemorySessionService {
        -dict~tuple, Session~ _sessions
        +create_session(app_name, user_id, state, session_id) Session
        +get_session(app_name, user_id, session_id) Session
        +list_sessions(app_name, user_id) list~Session~
        +append_event(session, event) Event
        +delete_session(app_name, user_id, session_id) None
    }
    class Session {
        +str id
        +str app_name
        +str user_id
        +list~Event~ events
        +dict~str, Any~ state
        +float last_update_time
    }
    class Event {
        +str author
        +str event_type
        +str content
        +float timestamp
    }
    InMemorySessionService "1" o-- "*" Session : keyed by (app_name, user_id, id)
    Session "1" *-- "*" Event : chronological events
```

## Scenarios

```gherkin
Feature: ADK Session Object Properties & Lifecycle

  Scenario: Creating a Session inspects exact default and initialized properties
    Given an InMemorySessionService
    When create_session is awaited with app_name="my_app", user_id="example_user", and state={"initial_key": "initial_value"}
    Then the returned Session has a non-empty string id, app_name="my_app", and user_id="example_user"
    And events is an empty list, state equals {"initial_key": "initial_value"}, and last_update_time is a positive float

  Scenario: Partitioning sessions across app_name and user_id namespaces
    Given "example_user" creates sessions under "app_alpha" and "app_beta" with the same session_id="thread-1"
    Then each (app_name, user_id, session_id) key maps to an independent Session object
    And listing sessions for "app_alpha" returns only "app_alpha" threads

  Scenario: Appending events updates events list, working state, and last_update_time
    Given an existing Session with empty events and t0 = session.last_update_time
    When append_event records a user message and a tool action with a state update
    Then session.events contains both Event objects in order
    And session.last_update_time advances to match the latest event timestamp

  Scenario: Retrieving and deleting a session via async lifecycle calls
    Given a created Session for app_name="my_app", user_id="example_user"
    When delete_session is awaited with that session's (app_name, user_id, id)
    Then subsequent get_session returns None and list_sessions no longer includes it

  Scenario: Rejecting duplicate session_id in the same namespace or deleting missing sessions
    Given a Session already exists for ("my_app", "example_user", "dup-id")
    When create_session is awaited with the same ("my_app", "example_user", "dup-id")
    Then a ValueError is raised
    When delete_session is awaited for a non-existent session_id
    Then a KeyError is raised
```
