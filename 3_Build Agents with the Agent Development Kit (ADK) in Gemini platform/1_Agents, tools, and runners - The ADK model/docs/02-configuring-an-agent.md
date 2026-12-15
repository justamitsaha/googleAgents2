# Configuring a Simple Agent

## Three Required Parameters
- **`name`**: Unique string identifier; used by coordinators when delegating tasks.
- **`model`**: Model identifier string (e.g., `"gemini-flash-latest"` alias future-proofs against static version pins like `gemini-2.5-flash`).
- **`instruction`**: System prompt defining persona, scope, boundaries, and tool usage rules (keep specific).

## Three Multi-Agent Parameters
- **`description`**: Single-sentence scope summary read by coordinator agents to route tasks to specialists.
- **`tools`**: List of Python functions auto-wrapped into tool schemas via docstring + type hints.
- **`output_key`**: Session-state key where ADK writes the agent's final response so downstream agents can read it automatically.

```python
billing_agent = Agent(
    name="billing_agent",
    model="gemini-flash-latest",
    description="Answers billing and payment questions.",
    instruction="You are a billing specialist...",
    tools=[lookup_account, list_invoices],
    output_key="billing_response",
)
```

- **Gotcha (`output_schema` vs `tools`)**: `output_schema` enforces structured JSON output instead of plain `output_key` text, **but is incompatible with `tools` on some models** — check model docs before combining them.
