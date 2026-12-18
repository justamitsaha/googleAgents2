# Grounding, Knowledge Routing & MCP Integration Specification

## 1. Background
- **Purpose**: Anchor agent responses to controlled sources rather than parametric memory, route queries deterministically across public web (`google_search`), private corpora (`VertexAiSearchTool` / per-store Vector Search), structured SQL (guarded against schema hallucination via 2-layer schema retrieval), and external MCP servers (`McpToolset` with `tool_filter` least privilege and synchronous `agent.py` definition).

## 2. Knowledge Routing & Grounding Architecture

```mermaid
flowchart LR
    Q["User Query"] --> RTR["Knowledge Router (Anti-Memory Policy)"]
    RTR -->|"Public web / current"| GS["google_search -> grounding_metadata"]
    RTR -->|"Private docs (Vertex AI)"| VS["VertexAiSearchTool -> grounding_metadata"]
    RTR -->|"Structured orders/accounts"| SCH["1. Retrieve Table Schema -> 2. Validate & Run SQL"]
    RTR -->|"External store"| MCP["McpToolset (Stdio / StreamableHTTP + tool_filter)"]
    GS --> ANS["Grounded Response + Citations"]
    VS --> ANS
    SCH --> ANS
    MCP --> ANS
```

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Runtime for grounding router, schema validation, and MCP filtering |
| `VertexAiSearchTool` | `GOOGLE_GENAI_USE_VERTEXAI=TRUE` | Vertex AI required; Google AI Studio is unsupported |
| MCP Transports | `StdioConnectionParams` / `StreamableHTTPConnectionParams` | Local dev/container vs. remote prod HTTP MCP servers |

## 4. Technical Design

### Grounding & MCP Contracts (`grounding_and_mcp.py`)
1. **`GoogleSearchTool` & `VertexAiSearchTool`:** Both return `GroundedResult(answers, grounding_metadata)`. `VertexAiSearchTool` raises `EnvironmentError` unless `GOOGLE_GENAI_USE_VERTEXAI == "TRUE"`.
2. **`SchemaGroundedSqlTool` (2-Layer SQL Grounding):**
   - Layer 1 (`retrieve_schema(table_name)`) retrieves approved column names.
   - Layer 2 (`execute_sql(sql, filter_key, filter_val)`) rejects any unapproved/hallucinated column with `ValueError` before reading rows.
3. **`VectorStoreTool`:** Dedicated per-store tool (`policy-corpus` vs. `product-catalog`) supporting hybrid query matching + keyword metadata filtering (`category_filter`, `sku_filter`).
4. **`McpToolset` & `validate_sync_agent_definition`:**
   - Restricts exposed MCP tools to `tool_filter` (raising `PermissionError` on filtered tools such as `delete_file`).
   - `validate_sync_agent_definition` rejects async/coroutine agent factories with `TypeError` because Cloud Run, GKE, and Agent Runtime require synchronous `agent.py` definitions.
5. **`KnowledgeRouterAgent`:** Routes by `query_type` and explicitly abstains (`grounded=False`) when no source returns a match instead of guessing from memory.

## 5. Gherkin Scenarios

```gherkin
Feature: Grounded Retrieval, Schema Guardrails, and Least-Privilege MCP

  Scenario: VertexAiSearchTool requires Vertex AI environment and rejects AI Studio
    Given GOOGLE_GENAI_USE_VERTEXAI is not "TRUE"
    When initializing or running VertexAiSearchTool
    Then it raises a configuration error explaining AI Studio is unsupported
    And with GOOGLE_GENAI_USE_VERTEXAI="TRUE" it returns results with grounding_metadata

  Scenario: Knowledge router refuses to guess from parametric memory when no source matches
    Given a knowledge router configured with private docs, web search, and SQL tools
    When asked a factual question with zero matching records in any source
    Then it abstains explicitly rather than inventing an answer

  Scenario: Two-layer schema grounding catches hallucinated SQL columns
    Given a structured orders table with columns [order_id, account_id, status, total_usd]
    When SQL references a hallucinated column "discount_secret"
    Then schema validation rejects the query before execution
    And valid queries matching the retrieved schema execute and return exact rows

  Scenario: Separate per-store unstructured tools support metadata filtering
    Given distinct search_policies and search_catalog tools
    When querying policies with category_filter="returns"
    Then only policy documents matching category="returns" are returned

  Scenario: McpToolset enforces tool_filter least privilege and synchronous definition
    Given an MCP server offering [list_directory, read_file, write_file, delete_file]
    When McpToolset sets tool_filter=["list_directory", "read_file"]
    Then delete_file is excluded and blocked
    And an async agent factory fails the Cloud Run / Agent Runtime synchronous check
```
