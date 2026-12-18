# Grounding and Enterprise Data Integration

## Purpose of This Document

An enterprise agent is only as trustworthy as the data sources behind it. Without strict grounding rules, language models blend stale parametric memory with retrieved passages, invent SQL column names that do not exist, pull irrelevant paragraphs from mixed vector indexes, or expose destructive MCP server operations.

**The purpose of this document** is to explain how ADK grounds responses to verified enterprise sources—routing queries deterministically across **public web search (`google_search`)**, **private Vertex AI corpora (`VertexAiSearchTool`)**, **schema-guarded SQL**, **per-store vector retrieval**, and **least-privilege `McpToolset` connections**—and to walk through how each guardrail and deployment rule works offline in this folder.

### What This Document Covers
1. **Grounding & Anti-Memory Knowledge Routing**: Choosing between `google_search`, `VertexAiSearchTool` (Vertex AI requirement), and custom system-of-record tools.
2. **Structured vs. Unstructured Data Integration**: Solving SQL schema hallucination (2-layer grounding) and semantic drift (per-corpus tools + metadata filtering).
3. **Connecting External Data with `McpToolset`**: Choosing `StdioConnectionParams` vs. `StreamableHTTPConnectionParams`, enforcing `tool_filter`, and avoiding the async-factory deployment trap.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`grounding_and_mcp.py`](grounding_and_mcp.py), [`enterprise_grounding_demo.py`](enterprise_grounding_demo.py), and [`tests/test_grounding_and_mcp.py`](tests/test_grounding_and_mcp.py).
5. **Local Verification**: Running the offline tests and enterprise grounding demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for grounding and MCP safety in new agent systems.

---

## 1. Grounding & Knowledge Routing

**Grounding** anchors every response to facts retrieved at query time from controlled sources rather than relying on the LLM's parametric training memory.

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

### Three Core Grounding Tools
- **`google_search`:** Built-in live public web search for current events or public pricing; returns citations in `grounding_metadata`.
- **`VertexAiSearchTool(data_store_id=...)`:** Searches private Vertex AI Agent Search datastores (internal docs, wikis, policies) with citation provenance.
  - **Environment requirement:** Requires `GOOGLE_GENAI_USE_VERTEXAI=TRUE` plus project and location settings—**Google AI Studio is not supported**.
- **Custom Python function tools:** Query structured systems of record directly (BigQuery, SQL databases, or internal REST APIs).

### Anti-Memory Knowledge Routing
Unless explicitly constrained in `instruction`, models naturally blend retrieved text with memorized guesses. Always encode three routing rules:
1. Map each query category to its exact tool.
2. Prohibit answering factual questions from parametric memory.
3. Instruct the agent to say explicitly when no tool returns a match rather than estimating.

When routing rules outgrow a single prompt, extract routing into a dedicated sub-agent that delegates via `transfer_to_agent` to single-source specialists.

---

## 2. Structured vs. Unstructured Data Integration

| Data Type | Examples | Answers | Primary Failure Mode | Mitigation |
|---|---|---|---|---|
| **Structured** | SQL DB, BigQuery, CRM | **"What"** (counts, statuses, totals) | **Schema hallucination** (invented columns or aliases) | Typed Python function tool + `ToolContext` auth check; **2-layer sequential grounding** (retrieve schema first, inject into prompt, then generate & validate SQL) |
| **Unstructured** | PDFs, policies, wikis | **"Why"** (rules, rationale, context) | **Semantic drift** (topically close but irrelevant passages) | `VertexAiSearchTool` for managed search, or custom **Vector Search 2.0** tool for hybrid semantic+keyword search, metadata filtering, and custom ranking |

### Multi-Source & Per-Store Design
- Route structured metrics queries to `sql_query_tool`, policy/procedure questions to `search_documents_tool`, and combined questions to both.
- Give each knowledge base its **own dedicated tool** (for instance, separate `search_policies` and `search_catalog` tools) so retrieval logic, metadata filters, and monitoring stay independent and tunable.

---

## 3. Connecting External Data with `McpToolset`

When you need to connect external datastores that lack built-in ADK tools (such as Pinecone, Spanner, Bigtable, or MongoDB), ADK most commonly acts as an **MCP client** via **`McpToolset`**, which discovers server tools, wraps them as ADK tools, and proxies calls.

```python
toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="npx",
            args=["-y", "@modelcontextprotocol/server-filesystem", "/data"],
        )
    ),
    tool_filter=["list_directory", "read_file"],
)
```

### Transports, Least Privilege & Deployment Gotcha
- **`StdioConnectionParams`:** Spawns a local MCP process over stdin/stdout (best for local dev and self-contained containers).
- **`StreamableHTTPConnectionParams`:** Connects to a remote HTTP MCP server (standard for production).
- **`tool_filter=[...]` (Least Privilege):** Restricts exposed tools to an explicit allowlist even when the MCP server offers dangerous mutations like `write_file` or `delete_file`.
- **Critical deployment rule:** Define your agent and `McpToolset` **synchronously** in `agent.py`. Async factory functions may work during local `adk web` runs **but fail in deployed environments** (Cloud Run, GKE, and Agent Runtime).

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models every grounding guardrail and MCP constraint offline:

1. **Grounding & MCP Module ([`grounding_and_mcp.py`](grounding_and_mcp.py)):**
   - `GoogleSearchTool` and `VertexAiSearchTool` return `GroundedResult` objects carrying `grounding_metadata` citations, and `VertexAiSearchTool` raises `EnvironmentError` unless `GOOGLE_GENAI_USE_VERTEXAI == "TRUE"`.
   - `SchemaGroundedSqlTool` implements 2-layer SQL grounding (`retrieve_schema()` followed by `execute_sql()`), raising `ValueError` before query execution if any requested or filtered column is absent from the schema.
   - `VectorStoreTool` provides separate per-corpus search (`policy-corpus` vs. `product-catalog`) with metadata filters (`category_filter`, `sku_filter`).
   - `McpToolset` supports both `StdioConnectionParams` and `StreamableHTTPConnectionParams`, blocks unlisted tools with `PermissionError`, and `validate_sync_agent_definition()` rejects async agent factories with `TypeError`.
   - `KnowledgeRouterAgent` routes queries by type and returns `grounded=False` (*"No matching source documents found; refusing to estimate."*) instead of guessing.
2. **Enterprise Grounding Demo ([`enterprise_grounding_demo.py`](enterprise_grounding_demo.py)):**
   - Synchronously constructs `build_support_router()` (checked by `validate_sync_agent_definition()`), executes internal docs, public web, structured SQL, and unknown-topic abstention queries, and confirms `McpToolset` exposes only `["list_directory", "read_file"]`.
3. **1-to-1 Gherkin Verification ([`tests/test_grounding_and_mcp.py`](tests/test_grounding_and_mcp.py) & [`specs/grounding-and-mcp.md`](specs/grounding-and-mcp.md)):**
   - Tests map 1-to-1 to [`specs/grounding-and-mcp.md`](specs/grounding-and-mcp.md), validating Vertex AI environment checks, anti-memory abstention, SQL column hallucination blocking, per-store metadata filtering, `tool_filter` least privilege, and synchronous definition enforcement.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and grounding demo:
- **Run all 5 tests:** `python -m unittest discover -s tests -v`
- **Run the enterprise grounding demo:** `python enterprise_grounding_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When wiring an agent to enterprise data sources in a brand-new project:

1. **Enforce anti-memory instructions from the start:** Require every factual claim to cite a retrieved source (`grounding_metadata`) and explicitly instruct the agent to abstain when tools return zero matches.
2. **Ground SQL in two layers:** Never let an LLM generate SQL against raw table names from memory—retrieve the table schema first and validate requested columns before execution.
3. **Split unstructured corpora into separate tools:** Give distinct domains (policies vs. product catalog) dedicated retrieval tools with strict metadata filters.
4. **Apply `tool_filter` to every `McpToolset`:** Expose only the exact read/query operations each agent needs, and keep agent + `McpToolset` initialization **synchronous** in `agent.py` so Cloud Run / Agent Runtime deployments never break.
5. **Verify environment requirements & negative paths offline:** Test `GOOGLE_GENAI_USE_VERTEXAI=TRUE` guards, hallucinated SQL columns, forbidden MCP calls, and empty-search abstentions in `unittest`.
