# Examine the Session Object

## Purpose of This Document

Before diving into advanced state prefixes or database-backed session services, it helps to inspect the exact Python object ADK uses to represent a conversation thread. Knowing which properties belong to a `Session`, how `SessionService` namespaces threads across apps and users, and how `events`, `state`, and `last_update_time` update together prevents subtle multi-tenant bugs later.

**The purpose of this document** is to examine the **ADK `Session` object anatomy** (`id`, `app_name`/`appName`, `user_id`/`userId`, `events`, `state`, `last_update_time`), trace the **async `InMemorySessionService` lifecycle** (`create_session`, `get_session`, `list_sessions`, `append_event`, `delete_session`), and walk through how every property and invariant is tested offline in this folder.

### What This Document Covers
1. **ADK `Session` Object Anatomy**: Every property on `google.adk.sessions.Session` and how `(app_name, user_id, session_id)` prevents collisions.
2. **Async `InMemorySessionService` Lifecycle**: Creating, inspecting, updating via `Event`, listing, and deleting session threads.
3. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`session_object.py`](session_object.py), [`inspect_session_demo.py`](inspect_session_demo.py), and [`tests/test_session_object.py`](tests/test_session_object.py).
4. **Local Verification**: Running the async offline test suite and inspection demo.
5. **Applying These Principles From Scratch in Any New Project**: A practical checklist for cleanly managing ADK `Session` objects in new apps.

---

## 1. ADK `Session` Object Anatomy

Managed by a `SessionService` (`google.adk.sessions.Session`), a `Session` is the programmatic container for a single chat thread:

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

### Core Properties Explained
- **Identification (3-Tuple Namespace):**
  - **`id`:** Unique identifier for this conversation thread (used to fetch or delete one specific session among many).
  - **`app_name`** *(camelCase REST/JSON field: `appName`)*: Identifies which agent application owns the thread (for example, `"id_modifier_workflow"`).
  - **`user_id`** *(camelCase REST/JSON field: `userId`)*: Binds the thread to a specific user.
  - *Why all three matter:* Keying storage by `(app_name, user_id, session_id)` isolates threads cleanly—even if `"app_alpha"` and `"app_beta"` both use `session_id="thread-1"` for the same user, they remain completely separate `Session` objects.
- **History (`events`):** Chronological list of `Event` objects (user messages, agent responses, tool actions); always starts empty (`[]`) when a session is created.
- **Session state (`state`):** Conversation-scoped mutable dictionary scratchpad for temporary working data; optionally seeded at creation (`state={"initial_key": "initial_value"}`).
- **Activity tracking (`last_update_time`):** Float Unix timestamp recording when the latest event occurred (`f"{session.last_update_time:.2f}"`).

---

## 2. `InMemorySessionService` Async Lifecycle

All `SessionService` operations are **async**:
- **`await create_session(app_name, user_id, state=..., session_id=...)`:** Provisions a new `Session` with optional initial `state`, empty `events`, a generated or explicit `id`, and an initial `last_update_time`.
- **`await get_session(app_name, user_id, session_id)`:** Looks up a thread by its composite key `(app_name, user_id, session_id)`, returning `None` if absent.
- **`await list_sessions(app_name, user_id)`:** Lists all active sessions belonging strictly to `(app_name, user_id)`.
- **`await append_event(session, event)`:** Records a new `Event` onto `session.events`, merges any `state_delta` into `session.state`, and advances `session.last_update_time`.
- **`await delete_session(app_name, user_id, session_id)`:** Removes the session thread cleanly when no longer needed.

### Canonical ADK Inspection Pattern
```python
from google.adk.sessions import InMemorySessionService, Session

temp_service = InMemorySessionService()
example_session = await temp_service.create_session(
    app_name="my_app",
    user_id="example_user",
    state={"initial_key": "initial_value"},
)
# Inspect id, app_name, user_id, state, events ([]), last_update_time
await temp_service.delete_session(
    app_name=example_session.app_name,
    user_id=example_session.user_id,
    session_id=example_session.id,
)
```

---

## 3. End-to-End Walkthrough of the Reference Implementation

This lesson folder models `Session`, `Event`, and the async `InMemorySessionService` offline:

1. **Session Object & Service ([`session_object.py`](session_object.py)):**
   - `Session` and `Event` expose all six core properties (`id`, `app_name`, `user_id`, `state`, `events`, `last_update_time`) plus `state_delta` and `timestamp`.
   - `InMemorySessionService` stores sessions keyed by `(app_name, user_id, session_id)`, enforces non-empty `app_name`/`user_id` and unique IDs (`ValueError`), applies `state_delta` updates and advances `last_update_time` in `append_event()`, and deletes cleanly via `delete_session()` (`KeyError` if missing).
2. **Async Inspection Demo ([`inspect_session_demo.py`](inspect_session_demo.py)):**
   - Creates a session with `state={"initial_key": "initial_value"}`, captures its initial snapshot (`events_count: 0`), appends a `user_input` `Event` carrying `state_delta={"mode": "compact"}`, inspects the updated snapshot (`events_count: 1`, merged state), and deletes the session (`active_sessions=0`).
3. **1-to-1 Gherkin Verification ([`tests/test_session_object.py`](tests/test_session_object.py) & [`specs/session-object.md`](specs/session-object.md)):**
   - Uses `unittest.IsolatedAsyncioTestCase` to verify default/initialized `Session` properties, `(app_name, user_id, session_id)` namespace isolation, `append_event` state + timestamp updates, `get`/`list`/`delete` lifecycle, and duplicate/missing-session errors.

---

## 4. Local Verification

From this lesson directory, run the async offline unit tests and inspection demo:
- **Run all 6 async tests:** `python -m unittest discover -s tests -v`
- **Run the session inspection demo:** `python inspect_session_demo.py`

---

## 5. Applying These Principles From Scratch in Any New Project

When working with ADK `Session` objects in any new project:

1. **Always pass consistent `(app_name, user_id, session_id)` keys:** Never omit `app_name` or reuse hardcoded `user_id`s across callers—namespace every session explicitly.
2. **Seed initial conversation context at `create_session`:** Pass known startup parameters via `state={...}` rather than injecting fake user messages into `events`.
3. **Update `state` and `last_update_time` through `append_event`:** Keep state mutations tied to `Event`s (`state_delta`) so history, state, and timestamps stay synchronized across `SessionService` implementations.
4. **Clean up ephemeral/test sessions explicitly:** Always `await delete_session(...)` after smoke tests or short-lived workflows, and verify async lifecycle behavior offline with `IsolatedAsyncioTestCase`.
