# Platform Persistence & Memory Lifecycle

## 1. Core Persistence Services on Gemini Platform
- **Agent Platform Sessions**: Maintains ordered interaction history (`SessionEvents`) between user and agent; serves as the source of truth for conversation context and memory extraction.
  - **ADK integration**: Once deployed to Gemini platform, ADK handles session creation, event logging, and retrieval automatically.
  - **Direct API**: Non-ADK clients or custom orchestrators can invoke Sessions API endpoints directly.
- **Memory Bank**: Generates, refines, stores, and retrieves personalized long-term facts across sessions.
  - **Memory generation**: Uses an LLM to extract and consolidate durable facts from conversation history.
  - **Managed storage & retrieval**: Persists extracted facts per user with managed indexing and lookup.
- **Skill Registry**: Private, low-latency repository of self-contained skill packages (instructions, executable code, docs) enabling dynamic capability discovery by intent.

## 2. Six-Step Sessions + Memory Bank Loop
1. **`RetrieveMemories`**: Load saved long-term facts for the user (either **all** via simple retrieval or **top relevant** via similarity search) and inject them into the active prompt.
2. **`CreateSession`**: Open a scoped conversation container at session start (`user_id` is **required** so extracted memories bind to the user).
3. **`ListEvents`**: Fetch active `SessionEvents` history from the session to assemble short-term conversation context.
4. **`AppendEvent`**: Persist each turn's user message, agent response, and tool actions as `SessionEvents` for both immediate continuity and future extraction.
5. **`GenerateMemories`**: Triggered at defined intervals (e.g., end of turn); automatically extracts/refines facts from stored session events into Memory Bank for current and future sessions.
6. **`CreateMemory`** *(memory-as-a-tool)*: Agent writes facts directly to Memory Bank when explicit control over what is persisted is required.
