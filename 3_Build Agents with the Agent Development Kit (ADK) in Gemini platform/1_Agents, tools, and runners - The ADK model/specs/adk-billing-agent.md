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

## 3. Gherkin Scenarios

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
