# Structured & Unstructured Data Integration

## Data Types & Failure Modes

| Data Type | Examples | Answers | Primary Failure Mode | Mitigation |
|---|---|---|---|---|
| **Structured** | SQL DB, BigQuery, CRM | **"What"** (counts, figures, aggregates) | **Schema hallucination** (invented columns/aliases) | Typed Python function tool + `ToolContext` auth check; **2-layer sequential grounding** (retrieve schema descriptions/patterns first, inject into prompt, then generate SQL) |
| **Unstructured** | PDFs, policies, wikis | **"Why"** (context, rationale) | **Semantic drift** (topically close, irrelevant passages) | `VertexAiSearchTool` for managed search, or custom **Vector Search 2.0** tool for hybrid semantic+keyword, metadata filtering, and custom ranking |

## Multi-Source Pattern
- Route structured queries to `sql_query_tool`, policy/procedure queries to `search_documents_tool`, and combined queries to both.
- Give each knowledge base its **own custom tool** (e.g., separate tools for policy corpus vs product catalog) so retrieval paths stay independent, tunable, and easy to monitor.
