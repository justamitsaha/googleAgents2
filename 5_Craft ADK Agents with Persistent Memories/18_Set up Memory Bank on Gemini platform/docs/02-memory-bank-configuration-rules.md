# Memory Bank Configuration Rules

All rule blocks inside `memory_bank_config` are optional and control how memories are extracted, consolidated, searched, and expired:

- **`generation_config`**: Selects the LLM performing extraction and consolidation (e.g., `gemini-2.5-flash`).
- **`similarity_search_config`**: Selects the embedding model (e.g., `text-embedding-005`) used both to locate candidate memories for consolidation and to run similarity retrieval.
- **`ttl_config`**: Sets `memory_revision_default_ttl` (e.g., `"31536000s"` for 365 days). Once elapsed, memories are hidden from retrieval and deleted. If omitted, memories never auto-expire unless set manually.
- **`disable_memory_revisions`**: Boolean (`False` by default) controlling revision snapshot retention.
- **`customization_configs`**:
  - **`memory_topics`**: Whitelist governing what is persisted; supports custom topics (pair with few-shot `generate_memories_examples`) and managed topics:
    - `USER_PERSONAL_INFO`
    - `USER_PREFERENCES`
    - `KEY_CONVERSATION_DETAILS`
    - `EXPLICIT_INSTRUCTIONS`
  - **`generate_memories_examples`**: Sample conversation -> expected memory pairs; optional for managed topics, strongly recommended for custom topics.
  - **`enable_third_person_memories`**: `False` = first-person default; `True` = third-person phrasing.
  - **`consolidation_config`**: Sets `revisions_per_candidate_count` (default `1`)—how many prior revisions Memory Bank examines when deciding to `ADD`, `UPDATE`, or `DELETE` a memory.
