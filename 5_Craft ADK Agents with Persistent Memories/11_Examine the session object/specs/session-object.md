# Spec: ADK `Session` Object & `InMemorySessionService`

## 1. Background
- **Purpose**: Inspect every field of `google.adk.sessions.Session` (`id`, `app_name`/`appName`, `user_id`/`userId`, `events`, `state`, `last_update_time`) and model the async lifecycle of `InMemorySessionService` (`create_session`, `get_session`, `list_sessions`, `append_event`, `delete_session`) keyed by `(app_name, user_id, session_id)`.
- **Why composite keying matters**: Partitioning sessions by `(app_name, user_id, session_id)` lets multiple applications and users share a `SessionService` instance safely without thread-ID collisions.

## 2. Visual Architecture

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

## 3. Pinned Versions
| Component / API | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Async lifecycle (`await create_session` / `get_session` / `delete_session`) |
| ADK Session API | `google.adk.sessions.Session`, `InMemorySessionService` | Modeled offline in `session_object.py` |
| API Field Aliases | `app_name` (`appName`), `user_id` (`userId`) | REST/JSON representations use camelCase |

## 4. Technical Design

### Session Object & Service Contracts (`session_object.py`)
1. **`Session` & `Event`:**
   - `Session` exposes `id`, `app_name`, `user_id`, `state` (defaults `{}`), `events` (defaults `[]`), and float Unix timestamp `last_update_time`.
   - `Event` records `author`, `event_type`, `content`, optional `state_delta`, and `timestamp`.
2. **`InMemorySessionService`:**
   - Stores sessions keyed by `(app_name, user_id, session_id)`, rejecting empty `app_name`/`user_id` or duplicate keys with `ValueError`.
   - `get_session()` returns `Session | None`; `list_sessions()` filters strictly by `(app_name, user_id)`; `append_event()` appends the event, merges `state_delta`, and advances `last_update_time`; `delete_session()` raises `KeyError` on missing sessions.

## 5. Gherkin Scenarios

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
