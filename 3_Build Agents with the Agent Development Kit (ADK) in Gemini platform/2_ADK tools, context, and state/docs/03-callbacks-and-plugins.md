# Callbacks & Plugins

Callbacks and plugins intercept execution without modifying agent or tool internals.

## Agent-Level Callbacks (6 Checkpoints)
Registered per `Agent` as three before/after pairs:
- **Agent**: `before_agent_callback` / `after_agent_callback` (access control, response enhancement).
- **Model**: `before_model_callback` / `after_model_callback` (input guardrails, prompt edits, response filtering).
- **Tool**: `before_tool_callback` / `after_tool_callback` (argument validation, output transform).
- **Return rule**: Return `None` to proceed normally; return a value to **short-circuit** the next step and use that return value as its result.

## Runner-Level Plugins (`BasePlugin`)
- Passed via `Runner(..., plugins=[...])`; apply across every agent, model, and tool call managed by the runner.
- **Precedence**: Plugin callbacks run **before** agent-level callbacks; if a plugin returns non-`None`, the agent-level callback is skipped too.
- **Extra hooks**: Also intercept incoming user messages, run start, and model/tool errors (return synthetic response or `None` to re-raise/retry).
- **Use callbacks** for single-agent logic; **use plugins** for cross-cutting concerns (logging, global guardrails, metrics, caching).
- **Lifetime gotcha**: Plugins initialize **once** per application — instance attributes persist across all sessions, not per session.
