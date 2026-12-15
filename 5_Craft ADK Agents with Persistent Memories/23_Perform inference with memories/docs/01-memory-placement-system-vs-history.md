# Memory Placement at Inference: System Instructions vs History

## 1. Hybrid Placement Strategy *(Recommended)*
- **System instructions**: Reserve for **stable, global memories** (e.g., user profile) needed across every turn; renders dynamically via templates:
  ```jinja
  {{ system_instructions }}
  <MEMORIES>
  Here is some information about the user:
  {% for retrieved_memory in data %}* {{ retrieved_memory.memory.fact }} {% endfor %}
  </MEMORIES>
  ```
- **Conversation history / tool output**: Place **transient, episodic, or multimodal memories** before history, before the latest user turn, or inside `load_memory(query, tool_context)` tool results.

## 2. Tradeoffs & Constraints
| Dimension | System Instructions | Conversation History / Tool Output |
|---|---|---|
| Authority & separation | High authority; keeps dialogue log clean | Mixed into turn sequence (noisier, more tokens) |
| Primary risks | **Over-influence** on unrelated topics | **Dialogue confusion** (model thinks it was spoken) |
| Key constraints | Needs dynamic prompt support; **incompatible with memory-as-a-tool**; **text-only** (no inline audio/image) | Must enforce perspective (use **first-person** for user memories); handles **multimodal** parts and reactive tool calls |
