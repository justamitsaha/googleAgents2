# Runner & `SessionService` Turn Lifecycle

1. **Start or resume**: App calls `create_session` for a new chat or provides an existing `session_id`.
2. **Provide context**: `Runner` calls `get_session` on `SessionService` and supplies `state` + `events` to the agent.
3. **Agent processing**: Agent evaluates the user query against conversation `events` and working `state`.
4. **Package Event**: Agent returns its response (plus optional state updates); `Runner` wraps both into an `Event`.
5. **Save interaction**: `Runner` calls `session_service.append_event(session, event)`—storing the event, updating persisted `state`, and advancing `last_update_time`.
6. **Ready for next turn**: Response returns to the user with the updated `Session` persisted for turn resumption.
7. **End conversation**: App calls `session_service.delete_session(...)` to purge finished session data (including relational DB rows or Vertex AI session records).
