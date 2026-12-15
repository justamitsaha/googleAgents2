# Spec: Pluggable `SessionService` Backends & Runner Lifecycle

## Architecture

```mermaid
flowchart TB
    Runner[ADK Runner\n7-Step Turn Loop] --> Iface[[SessionService Interface\ncreate / get / list / append_event / delete]]
    Iface --> Mem[InMemorySessionService\nEphemeral Dict]
    Iface --> DB[DatabaseSessionService\nSQLite / Postgres Tables: sessions, events]
    Iface --> VAI[VertexAiSessionService\nProject + GCS Bucket + Agent Runtime ID]
```

## Scenarios

```gherkin
Feature: Pluggable SessionService Backends and 7-Step Lifecycle

  Scenario: Swapping backends seamlessly under one Runner interface
    Given identical agent logic wrapped by Runner
    When Runner operates successively over InMemorySessionService, DatabaseSessionService, and VertexAiSessionService
    Then all three backends execute multi-turn conversations cleanly via the same interface

  Scenario: Persisting sessions and events in relational tables across DatabaseSessionService restarts
    Given a DatabaseSessionService configured with a sqlite file db_url
    When Runner completes turn 1 and closes the database connection
    And a new DatabaseSessionService instance opens the same db_url
    Then turn 2 resumes with turn 1 events and state intact and SQL tables contain sessions and events rows

  Scenario: Validating VertexAiSessionService infrastructure requirements
    Given a VertexAiSessionService configured without a project, GCS bucket, or Agent Runtime resource ID
    When initializing VertexAiSessionService
    Then a ValueError is raised naming the missing requirement
    When configured with valid project, gs:// bucket, and reasoning_engine_id
    Then sessions bind to the Agent Runtime resource path

  Scenario: Executing the 7-step Runner conversation lifecycle
    Given an active Runner backed by InMemorySessionService
    When a new user conversation completes turn 1 with a state update and resumes turn 2 on the same session_id
    Then get_session retrieves prior events and updated state on turn 2
    And append_event advances last_update_time after each turn

  Scenario: Cleaning up deleted sessions removes stored history
    Given a DatabaseSessionService holding a session with multiple persisted event rows
    When delete_session is called for that session
    Then get_session returns None and both sessions and events rows for that session are deleted
```
