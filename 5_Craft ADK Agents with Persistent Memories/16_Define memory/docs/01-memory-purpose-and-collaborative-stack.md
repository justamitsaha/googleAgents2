# Memory Purpose, Collaborative Stack & RAG Comparison

## 1. Symbiosis & Capabilities
- **Session <-> Memory**: Sessions supply raw dialogue; memories condense durable facts to cap session size, token cost, and latency.
- **Framework-agnostic sharing**: Decoupled memory managers store simple types (`str`, `dict`) so heterogeneous agents (e.g., ADK + LangGraph) share one knowledge base.
- **Four capabilities**:
  - **Personalization**: Retain preferences/facts across sessions (e.g., seat choice, favorite team).
  - **Context window management**: Compact verbose transcripts into summaries/facts.
  - **Data mining & insight**: Aggregate cross-user memories in privacy-preserving ways to detect common pain points.
  - **Self-improvement & adaptation**: Store *procedural memories* of tool/reasoning strategies that succeeded.

## 2. Seven-Component Collaborative Stack
1. **User**: Interaction source & identity (`user_id` via auth).
2. **Developer logic (conversation start)**: Deterministic hooks for *always-retrieve* and *always-generate*.
3. **Developer logic (conversation utterance)**: Optional *memory-as-a-tool* letting the LLM choose when to read/write.
4. **Agent framework** *(ADK, LangGraph)*: Provides session access, memory tools, and prompt stuffing; does not host long-term storage.
5. **Session storage** *(Agent Platform Sessions)*: Stores raw turn-by-turn dialogue fed into generation.
6. **Memory manager** *(Agent Platform Memory Bank)*: Active engine extracting, consolidating, compacting, and retrieving memories—not just a passive vector DB.
7. **External knowledge DB**: Static domain content (FAQs, docs, skills, DBs).

## 3. Memory vs RAG
- **RAG**: Static external world/business data -> *makes the agent an expert on facts*.
- **Memory**: Dynamic, curated user context -> *makes the agent an expert on the user*.
