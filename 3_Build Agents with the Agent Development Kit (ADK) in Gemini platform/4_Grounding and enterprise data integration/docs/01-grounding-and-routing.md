# Grounding & Knowledge Routing

**Grounding** anchors every response to facts retrieved at query time from controlled sources instead of stale parametric memory.

## Grounding Tools
- **`google_search`**: Built-in live public web search (current events, prices); returns `grounding_metadata` citations.
- **`VertexAiSearchTool(data_store_id=...)`**: Searches private Agent Search datastores (internal docs, wikis, policies) with citations.
  - **Requirement**: Needs `GOOGLE_GENAI_USE_VERTEXAI=TRUE` plus project/location settings; **Google AI Studio is not supported**.
- **Custom function tool**: Queries structured systems of record (BigQuery, SQL DB, REST API) directly.

## Knowledge Routing
- Models blend memory with retrieved text unless constrained in `instruction`:
  - Map each query type to its exact tool.
  - Prohibit answering factual questions from memory.
  - Instruct the agent to say when no tool returns a result rather than estimating.
- When routing rules outgrow a single prompt, extract routing into a dedicated sub-agent using `transfer_to_agent` to hand off to single-source specialists.
