# Agent Skills Format & Progressive Disclosure

## Open Skill Format (`agentskills.io`)
A skill is a portable, version-controlled folder anchored by **`SKILL.md`** (YAML frontmatter `name` + `description`, plus Markdown instructions) with optional `scripts/`, `references/`, and `assets/`.
- Enables domain expertise, repeatable auditable workflows, and cross-product reuse across 40+ compatible agents.

## Monolithic Prompts vs 3-Level Progressive Disclosure
Concatenating 10+ capability guides into a single system prompt burns thousands of tokens on every call (~10,000 tokens). **`SkillToolset`** reduces baseline usage by ~90% (~1,000 tokens) via three loading levels and three auto-generated tools:

| Level | Tool | Loaded Content | When Loaded |
|---|---|---|---|
| **L1 Metadata** | `list_skills` | `name` + `description` menu | Always at startup |
| **L2 Instructions** | `load_skill` | Full `SKILL.md` body | When the agent activates the skill |
| **L3 Resources** | `load_skill_resource` | Files in `references/`, `scripts/`, `assets/` | Only when L2 instructions require them |

## Best Practices
- **Descriptions are API docs**: Write specific `description` strings so L1 selection is unambiguous.
- **Start inline, graduate to files**: Keep <=10-line rules inline; move to directories when needing L3 references or reuse.
- **Review generated skills like code**: Apply human-in-the-loop review and ADK evals before deploying meta-skill outputs.
