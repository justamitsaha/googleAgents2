# Agent Definition, LRO Pattern & Lifecycle

## Agent Definition Fields
- **`id`**: Immutable resource name (cannot be changed after creation).
- **`base_agent`**: Foundation agent on the platform (e.g., `antigravity-preview-05-2026`).
- **`description`**: Optional summary text.
- **`system_instruction`**: Persona and behavioral rules.
- **`tools`**: Tools the agent is permitted to call.
- **`base_environment`**: Runtime and isolation bounds.

```python
agent = client.agents.create(
    id="cymbal-merch-analyst",
    base_agent="antigravity-preview-05-2026",
    system_instruction="You are the Cymbal merchandising analyst...",
)
```

## Creation & LRO Pattern
- **SDK**: Automatically polls the Long-Running Operation (LRO) and returns the created agent.
- **REST**: `create` returns an operation handle, not the agent. Poll until `done == True`, **then check for `error`** (an operation can finish `done` with an error instead of a result).

## Resource Lifecycle
- Stored as a persistent cloud resource independent of any interaction run.
- Supports full CRUD: create, read (`get`), list, update mutable fields (everything except `id`), and delete.
