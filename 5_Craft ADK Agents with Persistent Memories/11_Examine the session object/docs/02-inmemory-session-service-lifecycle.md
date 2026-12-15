# `InMemorySessionService` Lifecycle

## 1. Async Lifecycle Operations
- **`await create_session(app_name, user_id, state=..., session_id=...)`**: Provisions a `Session` with optional initial `state`, empty `events`, generated/explicit `id`, and initial `last_update_time`.
- **`await get_session(app_name, user_id, session_id)`**: Looks up a thread by the composite key `(app_name, user_id, session_id)`.
- **`await delete_session(app_name, user_id, session_id)`**: Removes the session thread cleanly when no longer needed.

## 2. Canonical ADK Inspection Pattern
```python
from google.adk.sessions import InMemorySessionService, Session

temp_service = InMemorySessionService()
example_session = await temp_service.create_session(
    app_name="my_app",
    user_id="example_user",
    state={"initial_key": "initial_value"},
)
# Read id, app_name, user_id, state, events ([]), last_update_time
await temp_service.delete_session(
    app_name=example_session.app_name,
    user_id=example_session.user_id,
    session_id=example_session.id,
)
```
