# Three Kinds of Tools

**Tools** are actions the model chooses to invoke during the reasoning loop (you declare what's available; the model chooses which to call, arguments, and order).

## 1. Built-in Tools (Inside Managed Sandbox)
- **Always-on**: `code_execution` and `filesystem` require no setup.
- **Opt-in**: `google_search` and web-page reading must be declared explicitly in `tools`. Search citations return in a separate **`annotations`** block for source provenance.

## 2. External Systems via MCP (`mcp_server`)
- Declare with `{"type": "mcp_server", "name": "...", "url": "..."}`.
- **Token rule**: Never store expiring auth tokens in the durable agent definition; pass fresh tokens at **interaction runtime**.

## 3. Local Functions (Host Process)
- Defined in your application code and passed to the SDK.
- Model requests the call → your process executes it → you return the result on the next turn.
- Use when logic must stay in your own process rather than the sandbox or a remote service.

```python
tools = [
    {"type": "code_execution"},   # always on
    {"type": "filesystem"},       # always on
    {"type": "google_search"},    # opt-in
    {"type": "mcp_server", "name": "inventory", "url": "https://mcp.example/inventory"},
]
```
