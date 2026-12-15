# Proactive vs Reactive Memory Retrieval Timing

## 1. Proactive Retrieval *(Every Turn)*
- Automatically loads memories at the start of every turn; ensures context availability, though non-memory turns still pay lookup latency unless cached.
- **Built-in tool**: `PreloadMemoryTool()` retrieves via similarity search on every turn.
- **Custom callback**: `before_model_callback` calls `memories.retrieve(scope=...)` and appends formatted facts into `llm_request.config.system_instruction`.

## 2. Reactive Retrieval *(Memory-as-a-Tool)*
- Agent inspects the prompt and calls memory only when needed—saving lookup work on unrelated turns, at the expense of an extra LLM decision turn when retrieval is triggered.
- **Built-in tool**: `LoadMemoryTool()`.
- **Custom tool**: `load_memory(query: str, tool_context: ToolContext)` invoking `tool_context.search_memory(query)`; describe **what memory types are stored** in the tool docstring so the LLM knows when to call it.
