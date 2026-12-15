"""Demonstrates grounded routing, two-layer SQL schema checking, and McpToolset filtering."""

from __future__ import annotations

import json
from typing import Any

from grounding_and_mcp import (
    GoogleSearchTool,
    KnowledgeRouterAgent,
    McpToolset,
    SchemaGroundedSqlTool,
    StdioConnectionParams,
    VectorStoreTool,
    VertexAiSearchTool,
    validate_sync_agent_definition,
)


def build_support_router() -> KnowledgeRouterAgent:
    """Synchronously instantiate the grounded router and McpToolset (deployment-safe)."""
    web = GoogleSearchTool([{"title": "Carrier Northeast Delay Alert", "snippet": "Storm delays shipping", "uri": "https://carrier.example/alerts"}])
    vertex = VertexAiSearchTool(
        data_store_id="projects/cymbal/locations/global/collections/default_collection/dataStores/policies",
        env={"GOOGLE_GENAI_USE_VERTEXAI": "TRUE"},
        corpus=[{"doc_id": "pol-1", "title": "30-Day Return Policy", "text": "Opened electronics return window is 30 days."}],
    )
    sql = SchemaGroundedSqlTool(
        schemas={"orders": {"order_id", "account_id", "status", "total_usd"}},
        tables={"orders": [{"order_id": "ORD-42", "account_id": "ACC-100", "status": "SHIPPED", "total_usd": 89.0}]},
    )
    policy_vec = VectorStoreTool(
        "policy-corpus",
        [{"id": "p1", "category": "returns", "title": "Return Eligibility", "text": "Receipt required for returns."}],
    )
    catalog_vec = VectorStoreTool(
        "product-catalog",
        [{"id": "c1", "sku": "UMB-101", "title": "Travel Umbrella", "text": "Windproof compact umbrella."}],
    )
    mcp = McpToolset(
        connection_params=StdioConnectionParams(
            command="npx",
            args=("-y", "@modelcontextprotocol/server-filesystem", "/data"),
        ),
        server_tools={
            "list_directory": lambda path="/data": ["q3_sales.csv"],
            "read_file": lambda path: f"contents-of:{path}",
            "write_file": lambda path, data: "written",
            "delete_file": lambda path: "deleted",
        },
        tool_filter=["list_directory", "read_file"],
    )
    return KnowledgeRouterAgent(
        google_search=web,
        vertex_search=vertex,
        sql_tool=sql,
        policy_search=policy_vec,
        catalog_search=catalog_vec,
        mcp_toolset=mcp,
    )


if __name__ == "__main__":
    validate_sync_agent_definition(build_support_router)
    router = build_support_router()
    output: dict[str, Any] = {
        "internal_docs": router.answer("internal_docs", "return window"),
        "public_web": router.answer("public_web", "Northeast storm shipping"),
        "structured_sql": router.answer("structured_sql", "SELECT order_id, status FROM orders", filter_key="order_id", filter_val="ORD-42"),
        "abstain_on_unknown": router.answer("internal_docs", "quantum toaster warranty"),
        "mcp_exposed_tools": router.mcp_toolset.exposed_tool_names,
    }
    print(json.dumps(output, indent=2))
