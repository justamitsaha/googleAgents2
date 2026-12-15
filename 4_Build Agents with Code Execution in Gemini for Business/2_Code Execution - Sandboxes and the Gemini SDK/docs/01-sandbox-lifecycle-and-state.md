# Code Execution Sandbox Lifecycle & State

## Lifecycle (`Create` → `Execute` → `Delete` / `TTL`)
1. **Create** (`< 1s`): Owned by a parent **Agent Engine**; pass `display_name` and `code_execution_environment` in `spec`.
2. **Execute** (`execute_code`): Runs Python (or JavaScript) and returns output. **Stateful across calls** — variables, imports, and loaded data (e.g., Pandas `df`) stay in memory for subsequent `execute_code` calls.
3. **Delete / TTL**: Configurable TTL up to **14 days**; every `execute_code` call **resets** the TTL timer. Explicitly `delete` to free immediately, or delete the parent Agent Engine with **`force=True`** to cascade-delete all owned sandboxes.

## State Isolation Rule
- State is scoped strictly to a single sandbox (`sandbox_resource_name`).
- Two different sandboxes share **zero** memory; creating a new sandbox starts fresh.
