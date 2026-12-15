# Four Skill Patterns & Skill Registry

## Four Progressive Disclosure Patterns
1. **Pattern 1 — Inline Skill**: `models.Skill(frontmatter=models.Frontmatter(name, description), instructions=...)` directly in Python for small, stable rules.
2. **Pattern 2 — File-Based Skill**: `load_skill_from_dir(Path(...))` loading `SKILL.md` (L2) + `references/` (L3).
3. **Pattern 3 — External Skill**: Identical `load_skill_from_dir(...)` over community or official skills (e.g., `uvx google-agents-cli setup`).
4. **Pattern 4 — Meta Skill (Skill Factory)**: An inline `skill-creator` embedding `skill-spec.md` and `example-skill.md` in `models.Resources(references=...)` to generate spec-compliant `SKILL.md` files at runtime:
   - `name`: kebab-case, max `64` chars
   - `description`: under `1024` chars
   - `SKILL.md`: under `500` lines (offload details to `references/`)

## Agent Runtime Skill Registry (`agentplatform.Client`)
- **Entities**:
  - **Skill** (mutable top-level entity: metadata, default revision, content)
  - **Skill revision** (immutable version snapshot)
- **Operations**:
  - `client.skills.create(skill_id=..., display_name=..., description=..., config={"local_path": ...})` *(LRO)*
  - `client.skills.retrieve(query=..., config={"top_k": ...})` *(semantic search)*
  - Plus `get`, `list`, and `delete`.
