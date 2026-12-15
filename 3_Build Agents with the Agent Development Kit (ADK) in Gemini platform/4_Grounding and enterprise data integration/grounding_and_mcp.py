"""Grounding tools, two-layer SQL schema guard, per-store Vector Search, and McpToolset."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

_SELECT_COLS_RE = re.compile(r"SELECT\s+(.*?)\s+FROM\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)


@dataclass(frozen=True)
class GroundedResult:
    """Grounded retrieval output paired with citation provenance."""

    answers: tuple[dict[str, Any], ...]
    grounding_metadata: tuple[dict[str, str], ...]


class GoogleSearchTool:
    """Built-in public web grounding tool returning grounding_metadata citations."""

    def __init__(self, web_index: list[dict[str, str]]) -> None:
        self._web_index = web_index

    def search(self, query: str) -> GroundedResult:
        terms = set(query.lower().split())
        hits = [
            doc for doc in self._web_index
            if terms.intersection(f"{doc['title']} {doc['snippet']}".lower().split())
        ]
        citations = tuple({"title": h["title"], "uri": h["uri"]} for h in hits)
        return GroundedResult(answers=tuple(hits), grounding_metadata=citations)


class VertexAiSearchTool:
    """Private Agent Search datastore tool (requires GOOGLE_GENAI_USE_VERTEXAI=TRUE)."""

    def __init__(
        self,
        data_store_id: str,
        env: Mapping[str, str],
        corpus: list[dict[str, str]],
    ) -> None:
        if env.get("GOOGLE_GENAI_USE_VERTEXAI", "").upper() != "TRUE":
            raise EnvironmentError(
                "VertexAiSearchTool requires GOOGLE_GENAI_USE_VERTEXAI=TRUE; "
                "Google AI Studio is not supported."
            )
        if not data_store_id:
            raise ValueError("data_store_id is required.")
        self.data_store_id = data_store_id
        self._corpus = corpus

    def search(self, query: str) -> GroundedResult:
        terms = set(query.lower().split())
        hits = [
            doc for doc in self._corpus
            if terms.intersection(f"{doc['title']} {doc['text']}".lower().split())
        ]
        citations = tuple(
            {"title": h["title"], "source": f"{self.data_store_id}/{h['doc_id']}"}
            for h in hits
        )
        return GroundedResult(answers=tuple(hits), grounding_metadata=citations)


class SchemaGroundedSqlTool:
    """Two-layer sequential SQL grounding: retrieve schema first, then validate and run."""

    def __init__(
        self,
        schemas: dict[str, set[str]],
        tables: dict[str, list[dict[str, Any]]],
    ) -> None:
        self._schemas = schemas
        self._tables = tables

    def retrieve_schema(self, table_name: str) -> set[str]:
        """Layer 1 (unstructured retrieval): fetch approved columns for `table_name`."""
        if table_name not in self._schemas:
            raise KeyError(f"Unknown table '{table_name}' in schema corpus.")
        return set(self._schemas[table_name])

    def execute_sql(self, sql: str, filter_key: str | None = None, filter_val: Any = None) -> list[dict[str, Any]]:
        """Layer 2 (structured execution): reject hallucinated columns before querying rows."""
        match = _SELECT_COLS_RE.search(sql.strip())
        if not match:
            raise ValueError(f"Unsupported SQL syntax: {sql}")

        cols_part, table_name = match.group(1).strip(), match.group(2).strip()
        allowed_cols = self.retrieve_schema(table_name)
        requested_cols = (
            list(allowed_cols)
            if cols_part == "*"
            else [c.strip() for c in cols_part.split(",") if c.strip()]
        )

        unknown = [c for c in requested_cols if c not in allowed_cols]
        if unknown:
            raise ValueError(f"Schema hallucination blocked; unknown columns {unknown} on '{table_name}'.")

        if filter_key and filter_key not in allowed_cols:
            raise ValueError(f"Schema hallucination blocked; unknown filter column '{filter_key}'.")

        rows = self._tables.get(table_name, [])
        if filter_key is not None:
            rows = [r for r in rows if r.get(filter_key) == filter_val]
        return [{c: r[c] for c in requested_cols} for r in rows]


class VectorStoreTool:
    """Dedicated per-corpus custom retrieval tool with hybrid keyword + metadata filtering."""

    def __init__(self, store_name: str, documents: list[dict[str, Any]]) -> None:
        self.store_name = store_name
        self._docs = documents

    def search(self, query: str, **metadata_filters: Any) -> GroundedResult:
        terms = set(query.lower().split())
        matches: list[dict[str, Any]] = []
        for doc in self._docs:
            if any(doc.get(k) != v for k, v in metadata_filters.items() if v is not None):
                continue
            if terms.intersection(f"{doc['title']} {doc['text']}".lower().split()):
                matches.append(doc)
        citations = tuple({"store": self.store_name, "doc_id": d["id"], "title": d["title"]} for d in matches)
        return GroundedResult(answers=tuple(matches), grounding_metadata=citations)


@dataclass(frozen=True)
class StdioConnectionParams:
    """Local process transport over stdin/stdout (local dev and self-contained containers)."""

    command: str
    args: tuple[str, ...]


@dataclass(frozen=True)
class StreamableHTTPConnectionParams:
    """Remote HTTP MCP transport (production deployments)."""

    url: str


class McpToolset:
    """MCP client connection with least-privilege `tool_filter` enforcement."""

    def __init__(
        self,
        connection_params: StdioConnectionParams | StreamableHTTPConnectionParams,
        server_tools: dict[str, Callable[..., Any]],
        tool_filter: list[str] | None = None,
    ) -> None:
        self.connection_params = connection_params
        self.tool_filter = list(tool_filter) if tool_filter is not None else None
        self._exposed_tools: dict[str, Callable[..., Any]] = {
            name: fn
            for name, fn in server_tools.items()
            if self.tool_filter is None or name in self.tool_filter
        }

    @property
    def exposed_tool_names(self) -> list[str]:
        return sorted(self._exposed_tools.keys())

    def call_tool(self, name: str, **kwargs: Any) -> Any:
        if name not in self._exposed_tools:
            raise PermissionError(
                f"MCP tool '{name}' is blocked by tool_filter={self.tool_filter}."
            )
        return self._exposed_tools[name](**kwargs)


def validate_sync_agent_definition(agent_or_factory: Any) -> None:
    """Enforce Lesson 4 rule: agent & McpToolset must be defined synchronously for deploy."""
    if inspect.iscoroutinefunction(agent_or_factory) or inspect.iscoroutine(agent_or_factory):
        raise TypeError(
            "Async agent/McpToolset factories fail in Cloud Run, GKE, and Agent Runtime; "
            "define the agent and McpToolset synchronously in agent.py."
        )


@dataclass
class KnowledgeRouterAgent:
    """Routes queries deterministically across grounded sources and refuses memory guessing."""

    google_search: GoogleSearchTool
    vertex_search: VertexAiSearchTool
    sql_tool: SchemaGroundedSqlTool
    policy_search: VectorStoreTool
    catalog_search: VectorStoreTool
    mcp_toolset: McpToolset

    def answer(self, query_type: str, query: str, **params: Any) -> dict[str, Any]:
        if query_type == "public_web":
            res = self.google_search.search(query)
        elif query_type == "internal_docs":
            res = self.vertex_search.search(query)
        elif query_type == "policy_vector":
            res = self.policy_search.search(query, category=params.get("category_filter"))
        elif query_type == "catalog_vector":
            res = self.catalog_search.search(query, sku=params.get("sku_filter"))
        elif query_type == "structured_sql":
            rows = self.sql_tool.execute_sql(
                query,
                filter_key=params.get("filter_key"),
                filter_val=params.get("filter_val"),
            )
            if not rows:
                return {"grounded": False, "answer": "No matching records found; refusing to estimate.", "citations": []}
            return {"grounded": True, "answer": rows, "citations": [{"source": "sql_query_tool"}]}
        elif query_type == "mcp":
            out = self.mcp_toolset.call_tool(params["tool_name"], **params.get("tool_args", {}))
            return {"grounded": True, "answer": out, "citations": [{"source": "mcp_toolset"}]}
        else:
            raise ValueError(f"Unknown query_type: {query_type}")

        if not res.answers:
            return {"grounded": False, "answer": "No matching source documents found; refusing to estimate.", "citations": []}
        return {
            "grounded": True,
            "answer": list(res.answers),
            "citations": list(res.grounding_metadata),
        }
