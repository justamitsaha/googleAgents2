# ADK `Session` Object Anatomy

## 1. Overview
- Managed by a `SessionService` (`google.adk.sessions.Session`) as the programmatic container for a single chat thread.

## 2. Core Properties
- **Identification**:
  - `id`: Unique identifier for the conversation thread (used to retrieve or delete a specific session among many).
  - `app_name` *(camelCase API field: `appName`)*: Identifies which agent application owns the thread (e.g., `"id_modifier_workflow"`).
  - `user_id` *(camelCase API field: `userId`)*: Binds the conversation thread to a specific user.
- **History (`events`)**: Chronological list of `Event` objects (user messages, agent responses, tool actions); starts empty (`[]`) on session creation.
- **Session state (`state`)**: Conversation-scoped mutable dictionary scratchpad for temporary working data; optionally initialized at creation (`state={"initial_key": "initial_value"}`).
- **Activity tracking (`last_update_time`)**: Float Unix timestamp recording when the latest event occurred (`f"{session.last_update_time:.2f}"`).
