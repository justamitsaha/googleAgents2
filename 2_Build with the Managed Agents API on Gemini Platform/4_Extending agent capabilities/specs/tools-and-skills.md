# Extending Capabilities Specification (Tools & Skill Registry)

## 1. Background
- **Purpose**: Separate tools (actions invoked by the model) from skills (mounted `SKILL.md` directories of procedures, scripts, and references), enforcing token hygiene on MCP declarations, search provenance annotations, and regional/versioned Skill Registry mounts.

## 2. Capabilities Architecture

```mermaid
flowchart LR
    DEF["Durable Agent (Global)"] --> T1["Built-in: code_execution, filesystem (always-on), google_search (opt-in -> annotations)"]
    DEF --> T2["MCP: mcp_server (name + url only; fresh token at interaction time)"]
    DEF --> T3["Local function (runs in host process)"]
    DEF --> SK["Mount /.agent/skills <- Regional Skill Registry (skill_versions pinned in prod)"]
```

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Runtime for tool validation, skill packaging, and offline tests |
| Skill Format | `SKILL.md` root + optional `scripts/`, `references/`, `assets/` | Anchored directory packaged via base64 JSON bundle |
| Default Skill Mount | `/.agent/skills` | Target path inside managed sandbox (`base_environment.sources`) |

## 4. Technical Design

### Tool Validation & Dispatch (`capabilities_registry.py`)
1. **`validate_tools_config(tools)`:**
   - Allows `ALWAYS_ON_TOOLS = ("code_execution", "filesystem")`, `OPT_IN_BUILTIN_TOOLS = ("google_search", "web_fetch")`, `"mcp_server"`, and `"local_function"`.
   - Rejects any `"mcp_server"` entry containing keys from `FORBIDDEN_DURABLE_MCP_KEYS = {"token", "auth_token", "headers", "authorization", "api_key"}` so expiring secrets are supplied only at interaction runtime.
2. **`run_opt_in_search(query, enabled_tools)`:** Requires `"google_search"` in `tools` (raising `PermissionError` otherwise) and returns source provenance in a separate `"annotations"` list.
3. **`run_local_function_turn(tool_call_request, local_registry)`:** Executes registered host-process functions and returns `{"tool_response": {"name", "result"}}` for the next turn.

### Regional Skill Registry (`package_skill_dir` & `RegionalSkillRegistry`)
1. **`package_skill_dir(skill_dir)`:** Requires `SKILL.md` at root, reads files recursively, extracts `description`, and base64-encodes the bundle into `SkillPackage`.
2. **`RegionalSkillRegistry(project, region)`:** Rejects `"global"` (skills are regional even though agents/interactions are global), publishes new immutable versions (`v1`, `v2`, ...) via LRO (`create_skill` / `poll_operation`), supports `list_skills()` + ranked `search(query)`, and resolves either pinned `.../skill_versions/vN` paths (prod) or unpinned `.../skills/<name>` paths (dev latest) into `/.agent/skills/<skill_name>/...`.

## 5. Gherkin Scenarios

```gherkin
Feature: Extending Agent Capabilities with Tools & Skills

  Scenario: Durable mcp_server rejects embedded auth tokens; runtime supplies fresh token
    Given a durable agent tools list containing an mcp_server entry
    When an auth token or header is embedded in the durable definition
    Then validation rejects it
    And supplying the token at interaction time succeeds

  Scenario: Opt-in google_search emits citations in a separate annotations block
    Given an agent configured with google_search in its tools list
    When search is executed during an interaction
    Then results include a separate annotations list for source provenance

  Scenario: Local function executes in the caller's own process across turns
    Given a local function registered with the SDK
    When the model emits a local tool call request
    Then the host process executes the function and returns the result on the next turn

  Scenario: Packaging a skill requires SKILL.md and publishes via regional LRO
    Given a skill directory containing SKILL.md, scripts, and references
    When packaged, base64-encoded, and submitted to a regional Skill Registry
    Then creation returns an LRO that resolves to a versioned skill (v1)

  Scenario: Production pins skill_versions while dev tracks latest
    Given a skill with v1 and v2 published in us-central1
    When prod mounts .../skill_versions/v1 and dev mounts .../skills/retail-decline-diagnosis
    Then prod stays pinned to v1 while dev resolves v2
```
