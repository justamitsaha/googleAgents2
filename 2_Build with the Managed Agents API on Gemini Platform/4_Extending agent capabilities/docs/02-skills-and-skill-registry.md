# Skills & the Skill Registry

A **skill** is a mounted directory of files and scripts (report templates, reusable procedures) that extends agent logic.

## Skill Structure & Publishing
- Directory anchored by a required **`SKILL.md`**, with optional `scripts/`, `references/`, and `assets/`.
- Workflow: package directory → encode → create in Skill Registry.
- **Regional scope**: Agents and interactions are **global**, while skills live in a **specific region**.
- Skill creation is an **LRO** — poll to completion like agent creation.

## Discovering & Mounting Skills
- Registry provides **ranked search** (describe requirements) and **listing** by project/region.
- Mount via a skill-registry entry in `base_environment.sources` targeting `/.agent/skills`.
- **Versioning (`skill_versions`)**:
  - **Production**: Pin a specific `skill_versions` path so updates cannot silently alter agent behavior.
  - **Development**: Track the latest version automatically.
