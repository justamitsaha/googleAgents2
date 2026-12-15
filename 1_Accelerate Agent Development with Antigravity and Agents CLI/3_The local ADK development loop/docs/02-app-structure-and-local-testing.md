# `app/agent.py` Structure & Local Testing

## Core Components in `app/agent.py`
1. **Tool functions**: Plain Python functions with typed parameters and specific docstrings (the LLM relies on docstrings to decide when/how to call each tool).
2. **`root_agent`**: `Agent` binding a pinned model (e.g., `gemini-2.5-flash` or `gemini-flash-latest`), `types.HttpRetryOptions(attempts=3)` for transient API retries, `instruction`, and `tools`.
3. **`app`**: Module-level `App(root_agent=root_agent, name="app")` — mandatory entry point discovered by `playground`, `eval`, and Agent Runtime.

```python
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

root_agent = Agent(
    name="root_agent",
    model=Gemini(
        model="gemini-flash-latest",
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction="You are a helpful assistant.",
    tools=[get_weather, get_current_time],
)

app = App(root_agent=root_agent, name="app")
```

- **Secrets**: Store keys/project settings in `.env` (never commit); document auth setup (`gcloud auth application-default login` or `GEMINI_API_KEY`) in `README.md`.

## 3 Local Testing Approaches
1. **Interactive Playground**: `agents-cli playground` (or `make playground`) starts local FastAPI + dev UI with hot reload on save.
   - **Chat panel**: Send messages or JSON payloads (e.g., `amount: 45` for auto-approve vs `amount: 250` for HITL pause).
   - **Execution Trace panel**: Inspect tool calls, arguments, return values, and final output.
2. **Ambient Pub/Sub Trigger**: Playground cannot trigger Pub/Sub directly; POST base64-encoded JSON via `curl` to `/apps/<app>/trigger/pubsub` and inspect the session at `http://localhost:8080/dev-ui/?app=<app>&userId=<subscription>`.
3. **Quick CLI Smoke Check**: `agents-cli run "Approve expense for $45 from bob@company.com, category meals"` for fast single-turn checks without launching the UI.
