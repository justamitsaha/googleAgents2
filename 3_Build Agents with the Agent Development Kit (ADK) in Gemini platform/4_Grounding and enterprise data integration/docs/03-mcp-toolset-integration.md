# Connecting External Data with `McpToolset`

## Model Context Protocol (MCP) in ADK
- ADK can act as an MCP server or **MCP client** (most common) via `McpToolset`, which discovers server tools, converts them to ADK tools, and proxies calls.
- Used for external stores lacking built-in ADK tools (e.g., Pinecone, Spanner, Bigtable, MongoDB).

## Connection Transports & Least Privilege
- **`StdioConnectionParams`**: Spawns a local process over stdin/stdout (local dev and self-contained containers).
- **`StreamableHTTPConnectionParams`**: Connects to a remote HTTP MCP server (production).
- **`tool_filter=[...]`**: Least-privilege allowlist exposing only required operations even if the MCP server offers more.

```python
toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(command="npx", args=["-y", "@modelcontextprotocol/server-filesystem", "/data"])
    ),
    tool_filter=["list_directory", "read_file"],
)
```

## Critical Deployment Rule
- Define the agent and `McpToolset` **synchronously** in `agent.py`.
- Async factory functions work in `adk web` **but fail in deployed environments** (Cloud Run, GKE, Agent Runtime).
