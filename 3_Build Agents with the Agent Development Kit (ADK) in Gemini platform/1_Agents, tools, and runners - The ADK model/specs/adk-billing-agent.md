# ADK Billing Agent & Runner Specification

## 1. Background
- **Purpose**: Implement the customer-support billing specialist example using ADK's four core components (`Agent`, `Model`, `Tools`, `Runner`), `adk create` module layout (`my_agent/agent.py` exposing `root_agent`), automatic Python tool schema generation, `output_key` session-state sharing, and `output_schema` + `tools` compatibility awareness.

## 2. Component Architecture

```mermaid
flowchart LR
    USER["User Prompt"] --> RUNNER["Runner (adk run / adk web / adk api_server)"]
    RUNNER -->|"Discovers module-level root_agent"| AGENT["Agent (name, model='gemini-flash-latest', instruction, description, output_key='billing_response')"]
    AGENT <-->|"Reasoning"| MODEL["Model (LLM)"]
    AGENT <-->|"Schema from signature + docstring"| TOOLS["Tools: lookup_account, list_invoices"]
    AGENT -->|"Writes final text"| STATE["Session State['billing_response']"]
```

## 3. Pinned Versions
| Component / Contract | Version / Value | Notes |
|---|---|---|
| Python | `>=3.11` | Required for ADK 2.x runtime and type-hint introspection |
| `google-adk` | `2.16.0` (with `adk_core.py` offline fallback) | Allows offline tests without live API credentials |
| Default Model Alias | `gemini-flash-latest` | Alias future-proofs against static model version retirement |

## 4. Technical Design

### ADK Core Contracts (`adk_core.py`)
1. **`Agent`:** Validates non-empty `name`, `model`, and `instruction`; supports multi-agent fields (`description`, `tools`, `output_key`); raises `ModelCompatibilityError` when `output_schema` is combined with non-empty `tools` unless `allow_tools_with_output_schema=True`.
2. **`build_tool_schema(fn)`:** Inspects `inspect.signature(fn)`, `get_type_hints(fn)`, and `inspect.getdoc(fn)` to emit JSON-schema parameter definitions and `required` lists.
3. **`load_root_agent(module)`:** Resolves mandatory module-level `root_agent` or raises `LookupError`.
4. **`LocalRunner.run(user_message, session_state)`:** Executes the turn loop (`model_call` → `tool_call` → `tool_result` → `final_response`), records `TraceEvent`s, and writes `final_response` to `session_state[agent.output_key]`.

### Billing Specialist Module (`my_agent/agent.py`)
- Defines typed tools `lookup_account(account_id: str)` and `list_invoices(account_id: str)` (returning structured `"NOT_FOUND"` / empty lists rather than raising on missing accounts), wires `billing_agent` with `output_key="billing_response"`, and exports `root_agent = billing_agent`.

## 5. Gherkin Scenarios

```gherkin
Feature: ADK Core Model, Agent Configuration & Local Runner

  Scenario: Agent requires name, model, and instruction
    Given an Agent constructor without name, model, or instruction
    When instantiating the Agent
    Then validation raises an error
    And a valid billing_agent with name, model, and instruction succeeds

  Scenario: ADK builds tool schema from function name, docstring, and type hints
    Given Python functions lookup_account(account_id: str) and list_invoices(account_id: str)
    When extracting ADK tool schemas
    Then each schema captures the function name, parameter types, required args, and docstring

  Scenario: Runner discovers module-level root_agent or fails if missing
    Given a Python module exposing root_agent vs a module missing root_agent
    When the runner loads the agent module
    Then it resolves root_agent successfully
    And raises LookupError when root_agent is absent

  Scenario: Runner executes tool dispatch, records trace, and writes output_key to session state
    Given billing_agent with output_key="billing_response" and tools=[lookup_account, list_invoices]
    When the runner processes "What is the balance for account ACC-100?"
    Then the trace records model_call, tool_call, tool_result, and final_response
    And session_state["billing_response"] contains the final response for downstream agents

  Scenario: Combining output_schema and tools triggers a model compatibility guard
    Given an Agent configured with both output_schema and non-empty tools
    When checking model compatibility for gemini-flash-latest
    Then the guard flags or rejects the incompatible combination unless explicitly supported
```
