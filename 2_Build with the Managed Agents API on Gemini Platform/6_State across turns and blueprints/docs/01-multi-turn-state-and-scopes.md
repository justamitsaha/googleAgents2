# Multi-Turn State & The Three State Scopes

## Maintaining State Across Turns
By default, every interaction starts with a fresh conversation and an empty sandbox. Reuse **two independent handles** to continue work across turns:
- **`previous_interaction_id`**: Restores prior conversation dialogue (earlier verdicts, found SKUs).
- **`environment`**: Re-attaches to the same sandbox (`env_id`), preserving mounted data, skills, and intermediate files.

```python
client.interactions.create(
    agent=AGENT,
    input=followup,
    previous_interaction_id=prev_id,   # continue conversation
    environment=env_id,                # reuse workspace
    background=True,
    store=True,
)
```

- **Gotcha**: Passing a fresh `environment` (or omitting `env_id`) on turn 2 creates an empty sandbox, discards turn 1's files, and re-pays provisioning cost.

## Three Nested State Scopes

| Scope | Lifetime | What Persists |
|---|---|---|
| **Environment scope** (outer) | Across multiple runs (when `env_id` is reused) | Entire sandbox workspace, installed tools, and intermediate files |
| **Interaction scope** (middle) | Single execution run | Files written during the run remain visible across iterations |
| **Iteration scope** (inner) | Single reason-act turn | Transient working context; resets each iteration while reading/writing sandbox files |
