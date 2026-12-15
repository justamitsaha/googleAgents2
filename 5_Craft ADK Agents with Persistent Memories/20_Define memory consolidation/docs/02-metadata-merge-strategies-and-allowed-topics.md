# Metadata Merge Strategies & `allowed_topics`

## 1. Metadata Merge Strategies (`metadata_merge_strategy`)
- **`MERGE`** *(Default)*: Combines existing and incoming metadata dicts; colliding keys overwrite with the incoming value.
- **`OVERWRITE`**: Replaces the updated memory's existing metadata entirely with incoming metadata.
- **`REQUIRE_EXACT_MATCH`**: Limits consolidation strictly to candidates whose existing metadata matches incoming metadata identically; non-matching candidates cannot be updated or merged.
- Typed metadata values: `string_value`, `double_value`, `bool_value`, `timestamp_value`.

## 2. Per-Request Topic Scoping (`allowed_topics`)
- Overrides full configured extraction for a single `generate(...)` request using `managed_memory_topic` and/or `custom_memory_topic_label`:
  ```python
  client.agent_engines.memories.generate(
      ...,
      config={
          "allowed_topics": [
              {"managed_memory_topic": "USER_PERSONAL_INFO"},
              {"custom_memory_topic_label": "business_feedback"},
          ]
      },
  )
  ```
