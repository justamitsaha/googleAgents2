# Three Ways to Update Session State

> Core rule: Always commit state mutations through `session_service.append_event()` so updates are tracked, persisted, and thread-safe.

## 1. Easy Way: `output_key` on `LlmAgent`
- Automatically writes the agent's final response into `state[output_key]`:
  ```python
  greeting_agent = LlmAgent(
      name="Greeter",
      model="gemini-flash-latest",
      instruction="Generate a short, friendly greeting.",
      output_key="last_greeting",
  )
  ```

## 2. Standard Way: `EventActions.state_delta`
- Use for multi-key updates, non-string values, scoped keys (`user:`, `app:`, `temp:`), or system events unrelated to agent text output:
  ```python
  actions_with_update = EventActions(state_delta={"task_status": "active", "user:login_count": 1, "temp:validation_needed": True})
  system_event = Event(invocation_id="inv_login_update", author="system", actions=actions_with_update, timestamp=time.time())
  await session_service.append_event(session, system_event)
  # Persisted state omits 'temp:validation_needed'
  ```

## 3. Context Way: `CallbackContext` / `ToolContext`
- Inside callbacks (`on_before_agent_call`, `on_after_agent_call`) or tools, read/write `context.state[...]`:
  ```python
  context.state["user_action_count"] = context.state.get("user_action_count", 0) + 1
  context.state["temp:last_operation_status"] = "success"
  ```
