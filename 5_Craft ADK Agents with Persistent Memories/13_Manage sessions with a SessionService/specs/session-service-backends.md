# Spec: Pluggable `SessionService` Backends & Runner Lifecycle

## 1. Background ("Why")

Hardcoding persistence logic inside an agent locks development, testing, and production to the same storage engine—making unit tests slow or tied to cloud credentials while production risks fragile ad-hoc SQL or unvalidated cloud configuration.

ADK separates agent reasoning from conversation storage through a single `SessionService` interface consumed by `Runner`:
- **Pluggable storage with zero agent rewrite:** Swapping `InMemorySessionService`, `DatabaseSessionService`, and `VertexAiSessionService` requires changing only service initialization—never the `Runner` loop or agent logic.
- **Fail-fast infrastructure validation:** Production backends like `VertexAiSessionService` validate required `project`, `gs://` `staging_bucket`, and `reasoning_engine_id` upfront with explicit `ValueError` checks before accepting traffic.
- **Relational integrity & deterministic cleanup:** `DatabaseSessionService` enforces primary keys on `(app_name, user_id, session_id)` and `ON DELETE CASCADE` foreign keys from `events` to `sessions` so `delete_session()` removes orphaned event history atomically.

## 2. Visual Architecture

```mermaid
flowchart TB
    Runner[ADK Runner\n7-Step Turn Loop] --> Iface[[SessionService Interface\ncreate / get / list / append_event / delete]]
    Iface --> Mem[InMemorySessionService\nEphemeral Dict]
    Iface --> DB[DatabaseSessionService\nSQLite / Postgres Tables: sessions, events]
    Iface --> VAI[VertexAiSessionService\nProject + GCS Bucket + Agent Runtime ID]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `sqlite3`, `asyncio`, `json`, `time`, `uuid`, `unittest`)
- **ADK Session Reference Surface:** `google.adk.sessions` (`InMemorySessionService`, `DatabaseSessionService`, `VertexAiSessionService`) and `Runner`
- **Database Schema Contract (`DatabaseSessionService`):** `sqlite+aiosqlite:///...` or `sqlite:///...` backing `sessions` and `events` tables with `PRAGMA foreign_keys = ON`

## 4. Technical Design

| Component | Role | Key Methods / Guarantees |
| :--- | :--- | :--- |
| `SessionService` (ABC) | Storage-agnostic lifecycle contract | `create_session`, `get_session`, `list_sessions`, `append_event`, `delete_session` |
| `InMemorySessionService` | Ephemeral dict in app RAM | Zero external deps; raises `ValueError` on duplicate ID, `KeyError` on missing session |
| `DatabaseSessionService` | SQLite/SQL persistent tables | Creates `sessions` + `events` with `ON DELETE CASCADE`; persists across instances; `inspect_table_counts()` |
| `VertexAiSessionService` | Managed GCP Agent Platform model | Validates `project`, `gs://` bucket, and `reasoning_engine_id`; derives `runtime_resource` path |
| `Runner` | 7-step conversation turn loop | `run_turn()` (steps 1–6: get/create -> append user event -> run agent -> append agent event), `close_session()` (step 7) |

**Lifecycle & Persistence Invariants:**
1. Every turn executed through `Runner.run_turn()` creates or resumes the `Session`, appends the `"user"` event, executes `agent_fn(user_message, session)`, and appends the `"agent"` event carrying `EventActions(state_delta=...)`.
2. `append_event()` always merges `state_delta` into persisted session state and advances `last_update_time = max(last_update_time, event.timestamp)`.
3. Calling `Runner.close_session()` / `delete_session()` removes both the session record and its associated events (`0` rows remaining in `sessions` and `events`).

## 5. Gherkin Scenarios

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
