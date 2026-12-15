"""Async demo mirroring the lesson's Session property inspection and cleanup."""

from __future__ import annotations

import asyncio
import json

from session_object import Event, InMemorySessionService


async def run_demo() -> dict[str, object]:
    """Create a session, inspect properties, append an event, and delete cleanly."""
    temp_service = InMemorySessionService()
    example_session = await temp_service.create_session(
        app_name="my_app",
        user_id="example_user",
        state={"initial_key": "initial_value"},
    )

    initial_snapshot = {
        "id": example_session.id,
        "app_name": example_session.app_name,
        "user_id": example_session.user_id,
        "state": dict(example_session.state),
        "events_count": len(example_session.events),
        "last_update_time": round(example_session.last_update_time, 2),
    }

    await temp_service.append_event(
        example_session,
        Event(
            author="user",
            event_type="user_input",
            content="Set mode to compact",
            state_delta={"mode": "compact"},
        ),
    )

    updated_snapshot = {
        "events_count": len(example_session.events),
        "state": dict(example_session.state),
        "last_update_time": round(example_session.last_update_time, 2),
    }

    await temp_service.delete_session(
        app_name=example_session.app_name,
        user_id=example_session.user_id,
        session_id=example_session.id,
    )

    return {
        "initial": initial_snapshot,
        "after_event": updated_snapshot,
        "remaining_after_delete": await temp_service.list_sessions(app_name="my_app", user_id="example_user"),
        "service_repr": repr(temp_service),
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_demo()), indent=2))
