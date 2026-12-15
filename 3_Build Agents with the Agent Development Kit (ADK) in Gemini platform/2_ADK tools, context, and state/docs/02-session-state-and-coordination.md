# Session State & Multi-Agent Coordination

Session state is a serializable key-value scratchpad shared across agents, tools, and callbacks.

## State Key Prefixes (Scope & Lifetime)
| Prefix | Scope | Lifetime |
|---|---|---|
| *(none)* | Session | Current conversation only |
| `user:` | User | Across all sessions for that user (preferences, profile) |
| `app:` | Application | Shared across all users (global config, templates) |
| `temp:` | Invocation | Shared across sub-agents in one invocation; cleared when it ends |

## Reading State in Instructions
- Use `{key}` (or `{key?}` if optional/may not exist) in `instruction`; ADK substitutes values before sending to the model:
  ```python
  instruction="You're helping {user:name}. Their preferred language is {user:language?}."
  ```

## Writing State Safely
- **Use**: `output_key` on an `Agent`, or assignment via `tool_context.state` / `callback_context.state` (ADK records event state deltas for `InMemorySessionService`, `DatabaseSessionService`, and `VertexAiSessionService`).
- **Avoid**: Mutating `session.state` directly outside managed contexts (breaks persistence and parallel safety).

## Coordination Contract
- `output_key` + state prefixes let `SequentialAgent` / `ParallelAgent` hand off results without coordinator plumbing.
- Define state key names, prefixes, and value shapes in a **shared constants module** so key renames never silently break downstream agents.
