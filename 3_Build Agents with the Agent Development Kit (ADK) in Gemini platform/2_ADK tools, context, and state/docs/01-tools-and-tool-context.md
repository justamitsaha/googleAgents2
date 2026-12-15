# ADK Tools & `ToolContext`

## Tool Schema Quality
ADK inspects Python functions to build the JSON schema sent to the model:
- **Function name**: Specific and descriptive (`lookup_account`, not `get_data`).
- **Docstring**: Most critical guide — describe purpose, parameters, and return/error shapes (e.g., `{'error': ...}`). **Do not document `ToolContext`**.
- **Type hints**: Annotate all parameters and return type for strict schemas.
- **Sequencing**: State multi-tool dependencies explicitly in `instruction` (models don't infer call order).
- **External tools**: MCP and OpenAPI tools integrate via the same `tools` list.

## `ToolContext` Capabilities
Add `tool_context: ToolContext` to a tool's signature; ADK injects it at runtime and hides it from the model schema.

1. **State access (`tool_context.state`)**: Read/write session state. Safe for authorization/policy checks (e.g., comparing requested ID against app-set `session_user_id` that the LLM cannot forge).
2. **Flow control (`tool_context.actions`)**:
   - `transfer_to_agent = "agent_name"` → hand off to another agent.
   - `escalate = True` → pass control up to parent agent.
   - `skip_summarization = True` → return raw tool output to model without summarizing.
3. **Artifacts (`load_artifact` / `save_artifact`)**: Store large binary/data payloads outside state and return values to avoid bloating the context window.
4. **Authentication**: `request_credential(auth_config)` and `get_auth_response()` for authenticated external APIs.
