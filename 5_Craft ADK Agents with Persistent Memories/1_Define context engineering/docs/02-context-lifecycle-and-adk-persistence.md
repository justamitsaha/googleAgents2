# Context Lifecycle & Persistence Architecture

## 4-Stage Per-Turn Lifecycle
1. **Retrieve**: Pull relevant memories, RAG documents, and recent events using the query and metadata.
2. **Assemble (blocking hot-path)**: Construct the full prompt within budget before the LLM call can proceed.
3. **Execute**: Run iterative LLM + tool calls, appending outputs to context until a final response is produced.
4. **Update / Consolidate (background)**: Persist new turn insights asynchronously after execution without blocking the user response.

## ADK Persistence Triad ↔ Gemini Platform

| ADK Component | Role | Gemini Platform Managed Service |
|---|---|---|
| **Session** | Temporary scratchpad for turn-by-turn state of one conversation | **Sessions on Gemini platform** |
| **Memory** | Long-term filing cabinet consolidating facts across sessions | **Memory Bank on Gemini platform** |
| **Skills** | On-demand, evolving domain expertise loaded when needed | **Skills Registry on Gemini platform** |
