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

## 3. Gherkin Scenarios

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
