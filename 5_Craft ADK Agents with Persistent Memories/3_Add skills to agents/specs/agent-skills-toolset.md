# Agent Skills, SkillToolset & Skill Registry Specification

## 1. Background
- **Purpose**: Implement `SkillToolset` progressive disclosure (L1 `list_skills`, L2 `load_skill`, L3 `load_skill_resource`), all 4 skill patterns (Inline, File-Based `load_skill_from_dir`, External, and Pattern 4 Meta Skill `skill-creator` generating validated `SKILL.md` outputs), and the `agentplatform.Client` Skill Registry (`Skill` + immutable `SkillRevision`, `create`, `retrieve`).

## 2. Progressive Disclosure & Skill Factory Flow

```mermaid
flowchart LR
    AGENT["Agent Startup (L1)"] -->|"list_skills()"| MENU["Name + Description Menu (~90% smaller)"]
    MENU -->|"Task matches -> load_skill(name)"| L2["L2: SKILL.md Instructions"]
    L2 -->|"Needs guide/spec -> load_skill_resource()"| L3["L3: references/style-guide.md or skill-spec.md"]
    L3 -->|"Meta Skill Factory"| GEN["Generate validated SKILL.md -> Save & load_skill_from_dir()"]
```

## 3. Pinned Versions
| Component / Spec | Value / Constraint | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for `SkillToolset` and Skill Registry simulation |
| `agentskills.io` Spec Limits | `name` kebab-case `<= 64` chars; `description < 1024` chars; `SKILL.md < 500` lines | Enforced by `validate_skill_spec()` |
| ADK & Registry APIs | `SkillToolset`, `load_skill_from_dir`, `agentplatform.Client` | Modeled offline in `skill_toolset_engine.py` |

## 4. Technical Design

### `SkillToolset`, Spec Validator & Registry (`skill_toolset_engine.py`)
1. **`models.Skill`, `Frontmatter`, `Resources`:** Represents inline and directory-loaded skills (`SKILL.md` + `references/`, `scripts/`, `assets/`).
2. **`validate_skill_spec` & `load_skill_from_dir`:** Parses YAML frontmatter, rejects non-kebab-case or `> 64`-char names, descriptions `>= 1024` chars, or `SKILL.md >= 500` lines, and loads L3 subdirectories.
3. **`SkillToolset` (3 Progressive Disclosure Levels):**
   - `list_skills()` (L1): exposes only `{name, description}` metadata at startup.
   - `load_skill(name)` (L2): returns full `SKILL.md` body on activation.
   - `load_skill_resource(skill_name, resource_path)` (L3): fetches `references/`, `scripts/`, or `assets/` files on demand.
4. **`AgentPlatformClient.skills`:** Stores mutable `SkillEntity` pointers alongside immutable `SkillRevision` snapshots (`rev-1`, `rev-2`, ...) and provides ranked `retrieve(query, top_k)`.

## 5. Gherkin Scenarios

```gherkin
Feature: Progressive Disclosure with SkillToolset and Skill Registry

  Scenario: SkillToolset cuts baseline tokens via L1/L2/L3 progressive disclosure
    Given a SkillToolset containing inline and file-based skills with L3 references
    When inspecting baseline L1 metadata via list_skills()
    Then only names and descriptions appear while L2 instructions and L3 references stay excluded
    And load_skill() and load_skill_resource() return L2 and L3 content on demand

  Scenario: File-based and external skills load identically via load_skill_from_dir
    Given skills/blog-writer/ containing SKILL.md and references/style-guide.md
    When load_skill_from_dir() loads the directory
    Then L1 frontmatter, L2 instructions, and L3 references are populated

  Scenario: Meta skill (skill-creator) reads L3 spec and produces valid SKILL.md
    Given skill-creator loaded in SkillToolset with references/skill-spec.md and references/example-skill.md
    When asked to create a "blog-intro-writer" skill
    Then it reads the L3 spec and outputs a valid SKILL.md passable to load_skill_from_dir()

  Scenario: Skill spec validator enforces kebab-case, length, and line limits
    Given a SKILL.md with uppercase name, >1024-char description, or >=500 lines
    When validate_skill_spec() checks the content
    Then it raises ValueError describing the violated agentskills.io rule

  Scenario: SkillRegistryClient stores mutable Skill + immutable SkillRevision and supports semantic retrieve
    Given a SkillRegistryClient
    When client.skills.create() publishes v1 and v2 of a skill
    Then Skill metadata updates while v1 and v2 remain immutable revisions
    And client.skills.retrieve(query, top_k=1) returns the closest matching skill
```
