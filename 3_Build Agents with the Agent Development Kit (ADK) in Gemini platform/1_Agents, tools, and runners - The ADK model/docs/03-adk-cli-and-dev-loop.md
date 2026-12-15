# ADK CLI & Local Development Loop

## Project Scaffold & Entry Point
- `adk create my_agent` generates: `agent.py`, `__init__.py`, and `.env` (for API keys).
- **Mandatory variable name**: Runner discovers the agent via a module-level variable named **`root_agent`** inside `agent.py` (any other name fails on startup).

## CLI Commands
| Command | Purpose |
|---|---|
| `adk create my_agent` | Scaffold new agent directory |
| `adk run my_agent` | Terminal REPL showing responses, tool calls, and returns |
| `adk web` | Browser UI (`http://localhost:8000`) with chat panel + step trace view |
| `adk api_server` | HTTP REST server streaming responses via the same runner |

## Iterative Loop
Write `agent.py` → `adk web` → send test message → inspect trace view (model calls, tool args, tool outputs) → refine `instruction` / `tools` → repeat.
