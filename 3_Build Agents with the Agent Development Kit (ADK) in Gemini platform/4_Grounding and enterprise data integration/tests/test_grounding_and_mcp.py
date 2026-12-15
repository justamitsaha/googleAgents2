"""Unit tests mapped to specs/grounding-and-mcp.md."""

from __future__ import annotations

import unittest

from enterprise_grounding_demo import build_support_router
from grounding_and_mcp import (
    McpToolset,
    SchemaGroundedSqlTool,
    StreamableHTTPConnectionParams,
    VertexAiSearchTool,
    validate_sync_agent_definition,
)


class GroundingAndMcpTests(unittest.TestCase):
    """Validates VertexAiSearchTool env checks, anti-memory routing, SQL schema guard, and MCP."""

    def test_scenario_vertex_ai_search_requires_vertex_env_not_ai_studio(self) -> None:
        with self.assertRaises(EnvironmentError):
            VertexAiSearchTool(
                data_store_id="ds-1",
                env={"GOOGLE_GENAI_USE_VERTEXAI": "FALSE"},
                corpus=[],
            )

        tool = VertexAiSearchTool(
            data_store_id="projects/p/locations/global/collections/default/dataStores/ds-1",
            env={"GOOGLE_GENAI_USE_VERTEXAI": "TRUE"},
            corpus=[{"doc_id": "d1", "title": "Refund Policy", "text": "Refund within 30 days."}],
        )
        res = tool.search("refund days")
        self.assertEqual(len(res.answers), 1)
        self.assertIn("ds-1/d1", res.grounding_metadata[0]["source"])

    def test_scenario_knowledge_router_abstains_when_no_source_matches(self) -> None:
        router = build_support_router()
        res = router.answer("internal_docs", "completely_nonexistent_topic_xyz")
        self.assertFalse(res["grounded"])
        self.assertIn("refusing to estimate", res["answer"])

    def test_scenario_two_layer_sql_grounding_blocks_hallucinated_columns(self) -> None:
        sql = SchemaGroundedSqlTool(
            schemas={"orders": {"order_id", "account_id", "status", "total_usd"}},
            tables={"orders": [{"order_id": "ORD-42", "account_id": "ACC-100", "status": "SHIPPED", "total_usd": 89.0}]},
        )
        with self.assertRaises(ValueError) as ctx:
            sql.execute_sql("SELECT order_id, discount_secret FROM orders")
        self.assertIn("Schema hallucination blocked", str(ctx.exception))

        rows = sql.execute_sql(
            "SELECT order_id, status FROM orders",
            filter_key="account_id",
            filter_val="ACC-100",
        )
        self.assertEqual(rows, [{"order_id": "ORD-42", "status": "SHIPPED"}])

    def test_scenario_separate_per_store_tools_and_metadata_filtering(self) -> None:
        router = build_support_router()
        policy_hit = router.answer("policy_vector", "receipt returns", category_filter="returns")
        self.assertTrue(policy_hit["grounded"])
        self.assertEqual(policy_hit["citations"][0]["store"], "policy-corpus")

        wrong_cat = router.answer("policy_vector", "receipt returns", category_filter="hr")
        self.assertFalse(wrong_cat["grounded"])

        catalog_hit = router.answer("catalog_vector", "windproof umbrella", sku_filter="UMB-101")
        self.assertTrue(catalog_hit["grounded"])
        self.assertEqual(catalog_hit["citations"][0]["store"], "product-catalog")

    def test_scenario_mcp_toolset_least_privilege_and_sync_deployment_rule(self) -> None:
        prod_mcp = McpToolset(
            connection_params=StreamableHTTPConnectionParams(url="https://mcp.cymbal.internal"),
            server_tools={
                "list_directory": lambda: ["a"],
                "read_file": lambda p: p,
                "write_file": lambda p: p,
                "delete_file": lambda p: p,
            },
            tool_filter=["list_directory", "read_file"],
        )
        self.assertEqual(prod_mcp.exposed_tool_names, ["list_directory", "read_file"])
        self.assertEqual(prod_mcp.call_tool("read_file", p="q3.csv"), "q3.csv")

        with self.assertRaises(PermissionError):
            prod_mcp.call_tool("delete_file", p="q3.csv")

        async def bad_async_factory():
            return prod_mcp

        with self.assertRaises(TypeError):
            validate_sync_agent_definition(bad_async_factory)

        validate_sync_agent_definition(build_support_router)


if __name__ == "__main__":
    unittest.main()
