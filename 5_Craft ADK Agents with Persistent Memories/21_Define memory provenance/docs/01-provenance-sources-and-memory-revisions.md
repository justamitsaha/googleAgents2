# Provenance Sources, `Memory` & `MemoryRevision`

## 1. Source Trust Categories
- **Bootstrapped data** *(CRM / internal systems)*: High trust; resolves cold-start for new users.
- **User input**: Explicit forms/commands carry high trust; implicit conversational extraction carries lower trust.
- **Tool output**: Low reliability / fast staleness; generating long-term memories from tool output is discouraged (prefer short-term caching).

## 2. `Memory` and `MemoryRevision` Lineage
- **`Memory`**: Current consolidated state (`name`: `.../memories/<id>`, `fact`, `scope`, `topics`, `create_time`, `update_time`), potentially blended from multiple requests/sources.
- **`MemoryRevision`** *(child resource `.../memories/<id>/revisions/<rev>`)*: Historical mutation snapshot recording `create_time`, `expire_time`, final `fact`, and `extracted_memories=[IntermediateExtractedMemory(fact=...)]` captured before consolidation.

## 3. Three Source Input Modes in `memories.generate(...)`
- **`direct_contents_source`**: Raw events dict + explicit `scope`; only memories sharing exact `scope` consolidate (best for custom session stores).
- **`vertex_session_source`**: References a platform session (`"session": "projects/.../sessions/..."`); defaults to `scope={"user_id": session.user_id}` unless overridden.
- **`direct_memories_source`**: Supplies pre-extracted facts (`{"direct_memories": [{"fact": "..."}]}`) so custom extractors/HITL still benefit from Memory Bank consolidation.
