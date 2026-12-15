# Memory-as-a-Tool & ADK Memory Bank Callbacks

## 1. Two Tool Source Patterns in `GenerateMemories`
- **Pattern A — Memory Bank extracts** (`direct_contents_source`): Tool passes conversation/turn events (`{"events": [{"content": user_content}]}`) and Memory Bank extracts + consolidates facts.
- **Pattern B — Agent extracts** (`direct_memories_source`): Agent extracts the fact itself and passes `{"direct_memories": [{"fact": query}]}`; Memory Bank skips topic extraction and directly consolidates against existing memories for `scope={"user_id": ..., "app_name": ...}`.

## 2. ADK Callback & Retrieval Interfaces (`VertexAiMemoryBankService`)
- **`add_session_to_memory`**: Triggers `GenerateMemories` from all events in the active `adk.Session`:
  ```python
  async def add_session_to_memory_callback(callback_context: CallbackContext):
      await callback_context.add_session_to_memory()
      return None
  ```
- **`search_memory`**: Triggers `RetrieveMemories` scoped by current `user_id` and `app_name` via built-in ADK tools (`LoadMemoryTool` or `PreloadMemoryTool`) or custom calls to `tool_context.search_memory(...)`.
