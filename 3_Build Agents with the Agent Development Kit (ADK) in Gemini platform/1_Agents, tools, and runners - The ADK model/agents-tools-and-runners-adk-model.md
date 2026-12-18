# Agents, Tools, and Runners: The ADK Model

## Purpose of This Document

Calling a raw LLM API works for a single prompt-and-reply, but real agents need structured tool schemas, multi-turn event loops, session state shared between specialists, and a consistent path from local debugging to production serving.

**The purpose of this document** is to explain the **Agent Development Kit (ADK)** mental model—why ADK separates **Agents**, **Models**, **Tools**, and **Runners**, how Python type hints and docstrings become LLM tool schemas automatically, how `output_key` shares results across multi-agent systems, and how the `adk` CLI and `root_agent` convention power the local development loop—demonstrated offline through a customer-support **billing specialist** agent.

### What This Document Covers
1. **Why ADK Over Raw Model APIs**: What orchestration plumbing ADK removes and when to choose it.
2. **The Four Core ADK Components**: Agents, Models, Tools, and the Runner event loop.
3. **Configuring a Specialist Agent**: Required vs. multi-agent parameters (`description`, `tools`, `output_key`) and the `output_schema` vs. `tools` gotcha.
4. **The ADK CLI & Local Loop**: `adk create`, mandatory `root_agent` discovery, `adk run`, `adk web`, and `adk api_server`.
5. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`adk_core.py`](adk_core.py), [`my_agent/agent.py`](my_agent/agent.py), [`adk_runner_demo.py`](adk_runner_demo.py), and [`tests/test_adk_model.py`](tests/test_adk_model.py).
6. **Local Verification**: Running the offline tests and billing-agent trace demo.
7. **Applying These Principles From Scratch in Any New Project**: A practical checklist for starting a clean ADK agent project.

---

## 1. What ADK Is & Why Use It

**ADK (Agent Development Kit)** is an open-source, model-agnostic agent framework supporting Gemini, Claude, Ollama, and LiteLLM across Python (most feature-complete), TypeScript, Go, Java, and Kotlin.

Instead of manually writing retry loops, JSON tool-call dispatchers, and conversation history assembly on top of raw SDKs, ADK lets your code declare **what** the agent should do while the framework handles the runtime plumbing. Choose ADK when you need:
- Managed tool orchestration (`ToolContext`, MCP, OpenAPI)
- Multi-step workflows and multi-agent collaboration
- Production operations (evaluation, observability, deployment)

Throughout this module, the running example is a **customer support system** (billing anomalies, order tracking, returns) built from focused specialist micro-agents coordinated together.

---

## 2. The Four Core Components of the ADK Model

```mermaid
flowchart LR
    USER["User Prompt"] --> RUNNER["Runner (adk run / adk web / adk api_server)"]
    RUNNER -->|"Discovers module-level root_agent"| AGENT["Agent (name, model='gemini-flash-latest', instruction, description, output_key='billing_response')"]
    AGENT <-->|"Reasoning"| MODEL["Model (LLM)"]
    AGENT <-->|"Schema from signature + docstring"| TOOLS["Tools: lookup_account, list_invoices"]
    AGENT -->|"Writes final text"| STATE["Session State['billing_response']"]
```

1. **Agents (Units of Work):**
   - **`Agent` (`LlmAgent`):** Uses an LLM as its reasoning engine to interpret user intent and choose tools.
   - **Workflow Agents:** Deterministic orchestration primitives without an LLM router (`SequentialAgent`, `ParallelAgent`, `LoopAgent`; ADK 2.0 also introduces graph `Workflow` for conditional routing).
2. **Models (Reasoning Engines):**
   A model identifier string configured *per agent*, allowing you to match fast/low-cost models to simple specialists and stronger models to complex coordinators.
3. **Tools (Capabilities):**
   Plain Python functions passed into `tools=[...]`—ADK automatically inspects the **function name, docstring, and type hints** to generate the tool schema for the LLM—alongside OpenAPI and MCP integrations.
   - *Design rule:* Have tools return structured status dictionaries (e.g., `{"status": "NOT_FOUND"}`) rather than raising uncaught exceptions so the model can explain missing records gracefully to the user.
4. **Runner (Execution Loop):**
   Drives the event loop: routes incoming user messages, sends schemas to the model, executes requested tools, feeds observations back, and streams events (`adk run` and `adk web` locally; the exact same runner architecture powers `adk api_server` on Cloud Run or GKE).

---

## 3. Configuring a Specialist Agent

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

### Three Required Parameters
- **`name`:** Unique string identifier; coordinator agents use this name when delegating tasks.
- **`model`:** Model identifier string. Using an alias like `"gemini-flash-latest"` future-proofs your configuration against static model version retirements.
- **`instruction`:** System prompt defining the agent's persona, scope boundaries, and rules for calling tools.

### Three Multi-Agent Parameters
- **`description`:** A concise one-sentence summary read by coordinator agents when deciding *which* specialist should handle a request.
- **`tools`:** List of Python functions auto-converted into JSON tool schemas from their signatures and docstrings.
- **`output_key`:** Session-state key where ADK automatically saves the agent's final response so downstream agents can read `session_state["billing_response"]` without extra plumbing.

> **Gotcha (`output_schema` vs. `tools`):** Setting `output_schema` forces structured JSON output instead of plain `output_key` text, **but combining `output_schema` with `tools` is incompatible on some models**. Always verify model compatibility before pairing both on the same `Agent`.

---

## 4. The ADK CLI, `root_agent` Discovery & Local Loop

Running `adk create my_agent` scaffolds a standard starter package containing `agent.py`, `__init__.py`, and `.env` (for API keys or Vertex AI settings—see [`my_agent/.env.example`](my_agent/.env.example)).

- **Mandatory `root_agent` variable:** All ADK CLI tools discover your agent via a module-level variable named **`root_agent`** inside `agent.py`. Renaming it causes startup discovery to fail. *(When using `agents-cli` templates in ADK 2.0, you also export `app = App(root_agent=root_agent, name="<agent_dir>")` alongside `root_agent`.)*

| Command | Purpose |
|---|---|
| `adk create my_agent` | Scaffold a new agent directory (`agent.py`, `__init__.py`, `.env`). |
| `adk run my_agent` | Run an interactive terminal REPL displaying model responses, tool calls, and returns. |
| `adk web` | Launch the local browser dev UI (`http://localhost:8000`) with a chat panel and step-by-step trace view. |
| `adk api_server` | Start an HTTP REST server streaming agent responses using the same runner. |

**The iterative local loop:** Write `agent.py` → launch `adk web` → send test prompts → inspect the trace view (model calls, tool arguments, tool return payloads) → refine `instruction` or `tools` → repeat.

---

## 5. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the ADK core concepts offline so every rule can be inspected and tested without live API calls:

1. **ADK Core Simulator ([`adk_core.py`](adk_core.py)):**
   - `Agent` enforces non-empty `name`, `model`, and `instruction`, and raises `ModelCompatibilityError` if `output_schema` and `tools` are combined without `allow_tools_with_output_schema=True`.
   - `build_tool_schema(fn)` uses `inspect.signature()`, `get_type_hints()`, and `inspect.getdoc()` to derive JSON parameter schemas and `required` fields directly from Python functions.
   - `load_root_agent(module)` mirrors ADK CLI discovery—returning `module.root_agent` or raising `LookupError` when missing.
   - `LocalRunner.run()` executes the turn loop (`model_call` → `tool_call` → `tool_result` → `final_response`), captures `TraceEvent`s, and writes the final text into `session_state[agent.output_key]`.
2. **Billing Specialist Agent ([`my_agent/agent.py`](my_agent/agent.py)):**
   - Implements `lookup_account(account_id: str)` and `list_invoices(account_id: str)` with Google-style docstrings and graceful `NOT_FOUND` / empty-list returns.
   - Configures `billing_agent` (`model="gemini-flash-latest"`, `output_key="billing_response"`) and exports `root_agent = billing_agent`.
3. **Runner Trace Demo ([`adk_runner_demo.py`](adk_runner_demo.py)):**
   - Loads `root_agent` from `my_agent.agent`, prints the generated tool schemas, runs `"Check balance and invoices for ACC-100"`, and shows the trace sequence and populated `session_state["billing_response"]`.
4. **1-to-1 Gherkin Verification ([`tests/test_adk_model.py`](tests/test_adk_model.py) & [`specs/adk-billing-agent.md`](specs/adk-billing-agent.md)):**
   - Verifies required `Agent` parameters, signature/docstring schema generation, `root_agent` discovery vs. `LookupError`, trace recording + `output_key` population, and the `output_schema` + `tools` compatibility guard.

---

## 6. Local Verification

From this lesson directory, run the offline unit tests and the runner trace demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the billing agent trace demo:** `python adk_runner_demo.py`

---

## 7. Applying These Principles From Scratch in Any New Project

When starting a new ADK agent project from scratch, apply these six practices from your first module:

1. **Follow the `root_agent` (and `app`) export contract:** Always define module-level `root_agent` in `agent.py` (and `app = App(root_agent=root_agent, name="<dir>")` for `agents-cli` workflows) so CLI tools and servers discover your agent immediately.
2. **Write tools for the LLM first:** Use explicit Python type hints, required vs. default parameters, and clear docstrings describing *when* to call the tool and what each parameter means—and return structured status dicts instead of crashing on missing records.
3. **Write a crisp `description` alongside `instruction`:** Even on a single agent, keep `description` to one clear scope sentence so a future coordinator agent can route to it accurately.
4. **Use `output_key` for multi-agent state handoffs:** Pass results cleanly via session state keys instead of stuffing previous agents' full transcripts into downstream prompts.
5. **Check `output_schema` + `tools` compatibility early:** Test whether your target model supports structured output alongside tool calling before building workflows that depend on both.
6. **Keep a `LocalRunner` + simulated `model_fn` test harness:** Verify required config fields, generated tool schemas, trace transitions, and `session_state[output_key]` offline in unit tests before spending tokens in `adk web`.
