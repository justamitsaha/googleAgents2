# `session.state` & Instruction Templating

## 1. Purpose of `session.state`
- Key-value map acting as the agent's conversation scratchpad (while `session.events` stores the immutable chronological transcript).
- **Four common uses**:
  - **Personalizing interactions**: e.g., `'user_preference_theme': 'dark'`
  - **Tracking task progress**: e.g., `'booking_step': 'confirm_payment'`
  - **Accumulating information**: e.g., `'shopping_cart_items': ['book', 'pen']`
  - **Making informed decisions**: e.g., `'user_is_authenticated': True`

## 2. State Key Scopes (Prefixes)
- **No prefix** (e.g., `task_status`): Scoped to the current session only.
- **`user:`** (e.g., `user:login_count`): Shared across all sessions for that user in the app.
- **`app:`** (e.g., `app:feature_flag`): Shared across all users and sessions of the app.
- **`temp:`** (e.g., `temp:validation_needed`): Temporary per-invocation state; **not persisted** across turns (discarded after `append_event`).

## 3. Injecting State into `LlmAgent` Instructions
- Wrap any state key in `{key}` inside `instruction`—ADK substitutes the value from `session.state` before calling the LLM:
  ```python
  story_generator = LlmAgent(
      name="StoryGenerator",
      model="gemini-flash-latest",
      instruction="Write a short story about a cat, focusing on the theme: {topic}.",
  )
  ```
