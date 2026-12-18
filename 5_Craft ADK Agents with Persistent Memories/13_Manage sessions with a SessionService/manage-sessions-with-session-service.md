# Managing Sessions with a Pluggable `SessionService`

## Purpose of This Document

This guide explains how ADK separates **conversation execution** (`Runner`) from **storage backends** (`SessionService`), enabling the exact same agent code to move cleanly from fast local memory tests to relational databases and managed Vertex AI infrastructure. You will learn why the five-method `SessionService` contract exists, how the three built-in implementations trade off persistence and operational setup, and how the 7-step `Runner` turn lifecycle coordinates session resumption, event persistence, and cleanup.

## What This Document Covers

1. **Why Decouple Storage Behind `SessionService`:** The core five-method interface (`create_session`, `get_session`, `list_sessions`, `append_event`, `delete_session`).
2. **Comparing the Three `SessionService` Backends:** Tradeoffs, requirements, and initialization patterns for `InMemorySessionService`, `DatabaseSessionService`, and `VertexAiSessionService`.
3. **The 7-Step `Runner` & `SessionService` Turn Lifecycle:** How every user message flows from session lookup through `append_event` persistence to deletion.
4. **Architecture & End-to-End Walkthrough:** Mapping the concepts onto [`session_service_backends.py`](session_service_backends.py), [`session_backends_demo.py`](session_backends_demo.py), [`specs/session-service-backends.md`](specs/session-service-backends.md), and [`tests/test_session_service_backends.py`](tests/test_session_service_backends.py).
5. **Local Verification:** Running the offline `unittest` suite and multi-backend demo script.
6. **Applying These Principles From Scratch:** Steps to adopt backend-agnostic session management and 7-step lifecycle tests in any new project.

---

## 1. Why Decouple Storage Behind `SessionService`

If your agent writes directly to Python dictionaries, SQLite tables, or cloud APIs inside its reasoning loop, every storage change forces you to rewrite agent code and breaks fast unit testing.

ADK eliminates that coupling with the **`SessionService` contract**, isolating five storage responsibilities behind one asynchronous interface:

| Method | Responsibility | Key Behavior |
| :--- | :--- | :--- |
| `create_session(...)` | Start conversations | Allocates a new `Session` keyed by `(app_name, user_id, session_id)` and prevents duplicate session collisions. |
| `get_session(...)` | Resume conversations | Loads an existing `Session` (including `state`, ordered `events`, and `last_update_time`), or returns `None`. |
| `append_event(session, event)` | Save progress | Appends an `Event` to history, applies `event.actions.state_delta` to state, and advances `last_update_time`. |
| `list_sessions(...)` | List conversations | Enumerates active sessions belonging to `(app_name, user_id)`. |
| `delete_session(...)` | Clean up | Purges finished/expired sessions and removes their stored event records. |

Because `Runner` depends only on `SessionService`, swapping storage backends is a configuration change rather than an application refactor.

---

## 2. Comparing the Three `SessionService` Backends

ADK provides three `SessionService` implementations tailored to different stages of development and deployment:

| Implementation | Storage & Persistence | Requirements | Best For |
| :--- | :--- | :--- | :--- |
| `InMemorySessionService` | App RAM dictionary (**ephemeral** — lost on restart) | Nothing extra | Quick prototyping, local unit tests, examples |
| `DatabaseSessionService` | Relational DB (`sessions`, `events` tables; **persists**) | Configured DB (`PostgreSQL`, `MySQL`, `SQLite`) via `db_url` | Self-managed persistent storage across restarts |
| `VertexAiSessionService` | Managed Agent Platform API (**persists & scales**) | GCP `project`, `gs://` `staging_bucket`, Agent Runtime `reasoning_engine_id` | Production GCP workloads on Agent Engine / Platform |

### Initialization Examples in ADK

For local development or SQLite-backed persistence via ADK:

```python
from google.adk.sessions import InMemorySessionService, DatabaseSessionService

mem_service = InMemorySessionService()
db_service = DatabaseSessionService(db_url="sqlite+aiosqlite:///./my_agent_data.db")
```

For production GCP workloads with `VertexAiSessionService`, fail fast if infrastructure configuration is incomplete—validating a non-empty `project`, a `gs://` `staging_bucket`, and a `reasoning_engine_id` so invalid deployments are caught at startup rather than mid-conversation.

---

## 3. The 7-Step `Runner` & `SessionService` Turn Lifecycle

Every multi-turn conversation follows a repeatable seven-step lifecycle managed jointly by `Runner` and `SessionService`:

1. **Start or resume:** The application calls `create_session` for a new conversation or supplies an existing `session_id` to continue one.
2. **Provide context:** `Runner` calls `get_session` on the configured `SessionService` and supplies persisted `state` plus `events` to the agent.
3. **Agent processing:** The agent evaluates the user's message alongside conversation `events` and working `state`.
4. **Package `Event`:** The agent produces its reply and optional `state_delta` updates; `Runner` wraps them in an `Event(author="agent", content=..., actions=EventActions(state_delta=...))`.
5. **Save interaction:** `Runner` calls `session_service.append_event(session, event)`—recording the event, merging `state_delta`, and advancing `last_update_time`.
6. **Ready for next turn:** The updated `Session` is persisted on the active backend, allowing subsequent turns (or even a restarted `DatabaseSessionService` instance) to resume cleanly.
7. **End conversation:** When the thread finishes, the application calls `session_service.delete_session(...)` (via `Runner.close_session(...)`) to remove the session and cascade-delete associated event rows.

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Runner[ADK Runner\n7-Step Turn Loop] --> Iface[[SessionService Interface\ncreate / get / list / append_event / delete]]
    Iface --> Mem[InMemorySessionService\nEphemeral Dict]
    Iface --> DB[DatabaseSessionService\nSQLite / Postgres Tables: sessions, events]
    Iface --> VAI[VertexAiSessionService\nProject + GCS Bucket + Agent Runtime ID]
```

Explore how the lesson files implement and verify this architecture offline:

1. **Specification ([`specs/session-service-backends.md`](specs/session-service-backends.md)):** Defines the SDD background, Mermaid diagram, pinned contracts, component invariants, and five Gherkin scenarios covering backend portability, SQLite persistence across restarts, Vertex AI startup validation, the 7-step lifecycle, and cascading cleanup.
2. **Core Implementation ([`session_service_backends.py`](session_service_backends.py)):**
   - `SessionService` defines the async 5-method ABC shared by all three backends.
   - `InMemorySessionService` stores `Session` objects in memory keyed by `(app_name, user_id, session_id)`.
   - `DatabaseSessionService` accepts `sqlite+aiosqlite:///...` or `sqlite:///...` URLs, enables `PRAGMA foreign_keys = ON`, creates `sessions` and `events` tables with `ON DELETE CASCADE`, and exposes `inspect_table_counts()` for direct SQL verification.
   - `VertexAiSessionService` enforces non-empty `project`, `gs://` `staging_bucket`, and `reasoning_engine_id` upfront (raising `ValueError` otherwise) and binds sessions to `projects/{project}/locations/{location}/reasoningEngines/{reasoning_engine_id}`.
   - `Runner` implements `run_turn()` (steps 1–6: fetching/creating the session, appending the `"user"` event, invoking `agent_fn`, and appending the `"agent"` event with `state_delta`) and `close_session()` (step 7). Because each turn records both a `"user"` event and an `"agent"` event, 1 turn adds `2` events and Turn 2's agent sees `3` prior events (`2` from Turn 1 plus Turn 2's incoming `"user"` event).
3. **Runnable Demo ([`session_backends_demo.py`](session_backends_demo.py)):** Runs the same `_echo_turn_agent` inside `Runner` across `InMemorySessionService`, a restarted `DatabaseSessionService` instance over SQLite (inspecting table counts before and after `close_session()`), and a validated `VertexAiSessionService`.
4. **Automated Tests ([`tests/test_session_service_backends.py`](tests/test_session_service_backends.py)):** `SessionServiceBackendsTests(unittest.IsolatedAsyncioTestCase)` maps 1-to-1 to the five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run the offline `unittest` suite and multi-backend demo script from inside this lesson directory (no network calls or GCP credentials required):

```powershell
python -m unittest discover -s tests -v
python session_backends_demo.py
```

Expected verification behavior:
- All 6 tests in `SessionServiceBackendsTests` pass (`OK`).
- `session_backends_demo.py` outputs JSON showing:
  - `in_memory_turns: 1`
  - `sqlite_resumed_reply: "Turn 2: Follow-up (prior events=3)"` after opening a fresh `DatabaseSessionService` on the same DB file
  - `sqlite_counts_before_delete: {"sessions": 1, "events": 4}` dropping to `sqlite_counts_after_delete: {"sessions": 0, "events": 0}` after `close_session()`
  - `vertex_runtime_resource: "projects/cymbal-prod/locations/us-central1/reasoningEngines/re-90210"` and `vertex_event_count: 2`.

---

## 6. Applying These Principles From Scratch in Any New Project

To keep session persistence portable, durable, and easy to test in any brand-new agent project:

1. **Inject `SessionService` Into `Runner`, Never Hardcode Storage:** Write all turn orchestration against the 5-method `SessionService` interface so dev, CI, and production share one execution path.
2. **Use `InMemorySessionService` for Fast Tests, `DatabaseSessionService` for Local/Self-Hosted Durability:** Point tests at RAM, and wire `sqlite+aiosqlite:///...` or Postgres via `db_url` when turns must survive process restarts.
3. **Validate Cloud Infrastructure at Startup:** Whenever binding to `VertexAiSessionService`, assert `project`, `gs://` `staging_bucket`, and `reasoning_engine_id` during initialization so misconfigurations fail immediately with actionable errors.
4. **Enforce Cascading Event Deletion:** Configure `ON DELETE CASCADE` (or equivalent cleanup) from event records to parent sessions so `delete_session()` never leaves orphaned event rows behind.
5. **Test Restart Resumption & Cleanup Offline:** Include Gherkin scenarios and `unittest` cases that close and recreate the database service on the same `db_url`, verify event counts across turns, and confirm `0` rows remain after deletion.
