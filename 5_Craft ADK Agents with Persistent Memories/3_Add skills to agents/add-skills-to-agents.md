# Add Skills to Agents

## Purpose of This Document

Concatenating ten or more capability playbooks directly into a system prompt burns thousands of tokens on every turn—even when the user only needs one simple workflow. Worse, hardcoding every procedure into `instruction` makes domain updates painful to audit, version, and reuse across teams.

**The purpose of this document** is to explain how the open **`agentskills.io`** skill format and ADK's **`SkillToolset`** replace monolithic prompts with **three-level progressive disclosure (`L1` / `L2` / `L3`)**, compare the **four skill-loading patterns** (Inline, File-Based, External, and Meta Skill Factory), and show how the **Skill Registry (`agentplatform.Client`)** versions and retrieves skills—all verified offline in this folder.

### What This Document Covers
1. **The Open Skill Format & 3-Level Progressive Disclosure**: How `list_skills`, `load_skill`, and `load_skill_resource` cut baseline prompt tokens dramatically.
2. **Four Progressive Disclosure Patterns**: Inline, File-Based, External, and Meta Skill (`skill-creator`) with `agentskills.io` spec limits.
3. **Agent Runtime Skill Registry (`agentplatform.Client`)**: Mutable `Skill` pointers, immutable `SkillRevision` snapshots, LRO creation, and semantic retrieval.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`skill_toolset_engine.py`](skill_toolset_engine.py), [`skill_factory_demo.py`](skill_factory_demo.py), [`skills/blog-writer/SKILL.md`](skills/blog-writer/SKILL.md), and [`tests/test_agent_skills.py`](tests/test_agent_skills.py).
5. **Local Verification**: Running the offline test suite and skill-factory demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for authoring, validating, and publishing agent skills.

---

## 1. Open Skill Format & 3-Level Progressive Disclosure

### What a Skill Is (`agentskills.io`)
A **skill** is a portable, version-controlled folder anchored by **`SKILL.md`** (YAML frontmatter containing `name` and `description`, followed by Markdown instructions) plus optional `scripts/`, `references/`, and `assets/` directories. Because the format follows `agentskills.io`, the same skill works across 40+ compatible AI coding and agent tools.

### How `SkillToolset` Eliminates Prompt Bloat
Instead of pasting 10+ playbooks (~10,000 tokens) into the prompt upfront, **`SkillToolset`** exposes three auto-generated tools that load content across three progressive levels (~90% baseline token reduction):

```mermaid
flowchart LR
    AGENT["Agent Startup (L1)"] -->|"list_skills()"| MENU["Name + Description Menu (~90% smaller)"]
    MENU -->|"Task matches -> load_skill(name)"| L2["L2: SKILL.md Instructions"]
    L2 -->|"Needs guide/spec -> load_skill_resource()"| L3["L3: references/style-guide.md or skill-spec.md"]
    L3 -->|"Meta Skill Factory"| GEN["Generate validated SKILL.md -> Save & load_skill_from_dir()"]
```

| Level | Auto-Generated Tool | Content Loaded | When Loaded |
|---|---|---|---|
| **L1 Metadata** | `list_skills` | `name` + `description` menu | Always at startup |
| **L2 Instructions** | `load_skill` | Full `SKILL.md` Markdown body | Only when the agent activates that skill |
| **L3 Resources** | `load_skill_resource` | Files inside `references/`, `scripts/`, `assets/` | Only when L2 instructions call for them |

**Authoring best practices:**
- **Treat `description` like an API doc:** Specific, unambiguous descriptions ensure the model chooses the right skill at L1.
- **Start inline, graduate to files:** Keep short (`<= 10`-line) rules inline; move to directories once you need L3 `references/` or cross-team reuse.
- **Review generated skills like code:** Apply human-in-the-loop review and ADK evals before deploying outputs from a meta skill.

---

## 2. Four Progressive Disclosure Patterns

1. **Pattern 1 — Inline Skill:**
   Define `models.Skill(frontmatter=models.Frontmatter(name, description), instructions=...)` directly in Python for small, stable checklists.
2. **Pattern 2 — File-Based Skill:**
   Call `load_skill_from_dir(Path(...))` to load `SKILL.md` (L2) and subdirectories like `references/` (L3) from your repo.
3. **Pattern 3 — External Skill:**
   Use the identical `load_skill_from_dir(...)` loader over community or official skills (such as those installed by `uvx google-agents-cli setup`).
4. **Pattern 4 — Meta Skill (The Skill Factory):**
   An inline `skill-creator` skill that embeds `skill-spec.md` and `example-skill.md` inside `models.Resources(references=...)` so the agent can read L3 spec rules and synthesize compliant `SKILL.md` files enforcing:
   - `name`: kebab-case, max **`64`** characters
   - `description`: under **`1024`** characters
   - `SKILL.md`: under **`500`** lines (offload deeper guides into `references/`)

---

## 3. Agent Runtime Skill Registry (`agentplatform.Client`)

When sharing skills across agents in production, the **Skill Registry** manages two distinct entities:
- **Skill:** Mutable top-level entity holding metadata, description, and a `default_revision` pointer.
- **Skill revision:** Immutable snapshot of a published skill version (`rev-1`, `rev-2`, ...).

Core registry operations:
- `client.skills.create(skill_id=..., display_name=..., description=..., config={"local_path": ...})` *(Long-Running Operation)*
- `client.skills.retrieve(query=..., config={"top_k": ...})` *(semantic search over registered skills)*
- Plus `get`, `list`, and `delete`.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder demonstrates all four patterns, progressive disclosure token savings, and Skill Registry versioning offline:

1. **Toolset & Registry Engine ([`skill_toolset_engine.py`](skill_toolset_engine.py)):**
   - Mirrors `google.adk.skills.models` (`Frontmatter`, `Resources`, `Skill`).
   - `validate_skill_spec()` enforces the `agentskills.io` limits (`kebab-case`, `<= 64` name, `< 1024` description, `< 500` lines).
   - `load_skill_from_dir()` validates and loads `SKILL.md` plus `references/`, `scripts/`, and `assets/`.
   - `SkillToolset` implements `list_skills()` (L1), `load_skill()` (L2), `load_skill_resource()` (L3), and `measure_baseline_savings()`.
   - `AgentPlatformClient.skills` creates immutable `SkillRevision` snapshots (`rev-1`, `rev-2`) while updating the mutable `SkillEntity`, and ranks matches in `retrieve()`.
2. **Sample File-Based Skill ([`skills/blog-writer/SKILL.md`](skills/blog-writer/SKILL.md)):**
   - Demonstrates L2 instructions pointing on demand to [`skills/blog-writer/references/style-guide.md`](skills/blog-writer/references/style-guide.md) (L3).
3. **4-Pattern Demo ([`skill_factory_demo.py`](skill_factory_demo.py)):**
   - Combines Pattern 1 (`seo-checklist`), Pattern 2 (`blog-writer`), and Pattern 4 (`skill-creator`) inside one `SkillToolset`, synthesizes a validated `blog-intro-writer` skill from L3 `skill-spec.md`, publishes `blog-writer` to `AgentPlatformClient`, and runs `retrieve()`.
4. **1-to-1 Gherkin Verification ([`tests/test_agent_skills.py`](tests/test_agent_skills.py) & [`specs/agent-skills-toolset.md`](specs/agent-skills-toolset.md)):**
   - Verifies L1/L2/L3 token savings (`79.42%` reduction in demo), identical file/external loading, `skill-creator` synthesis + reload, spec-validator rejections (`Not_Kebab_Case`, `>1024` chars, `>=500` lines), and immutable registry revisions.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and skill-factory demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the 4-pattern skills demo:** `python skill_factory_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When equipping a new agent project with modular capabilities from scratch:

1. **Keep startup prompts slim with `SkillToolset`:** Expose an L1 `name` + `description` menu at startup and load full L2 `SKILL.md` bodies and L3 `references/` only when needed.
2. **Write sharp `description` fields:** Treat every skill's `description` as its routing contract so L1 discovery triggers reliably.
3. **Graduate from inline to `SKILL.md` directories cleanly:** Start small rules as inline `models.Skill` objects and promote them to `skills/<name>/SKILL.md` + `references/` as they grow past ~10 lines.
4. **Lint every skill against `agentskills.io` limits in CI:** Enforce kebab-case `name <= 64`, `description < 1024`, and `SKILL.md < 500` lines automatically.
5. **Publish immutable revisions & review generated skills:** Version shared skills in Skill Registry, and always apply human review plus evals to any skill synthesized by a meta-skill factory.
