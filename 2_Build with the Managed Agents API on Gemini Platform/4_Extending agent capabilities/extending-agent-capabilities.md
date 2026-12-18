# Extending Agent Capabilities: Tools and the Skill Registry

## Purpose of This Document

A base agent with only a system prompt cannot query live inventory, inspect external web sources, run domain-specific diagnosis scripts, or keep credentials safe across long-lived deployments. However, dumping every script into a prompt or hardcoding auth tokens into a durable agent config introduces token drift, stale secrets, and brittle behavior.

**The purpose of this document** is to explain the two complementary mechanisms for extending a Managed Agent—**Tools** (runtime actions across three execution boundaries) and **Skills** (versioned `SKILL.md` directories mounted from a regional Skill Registry)—and to show how token hygiene, search provenance, local turn execution, and `skill_versions` pinning are implemented and verified offline in this folder.

### What This Document Covers
1. **Tools vs. Skills**: Understanding the difference between actions the model invokes and mounted procedure packages.
2. **The Three Kinds of Tools**: Built-in sandbox tools (always-on vs. opt-in `annotations`), external `mcp_server` declarations (runtime-only tokens), and host-process local functions.
3. **Skills & the Regional Skill Registry**: Packaging `SKILL.md` directories, regional LRO publishing, ranked discovery, and pinning `skill_versions` in production.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`capabilities_registry.py`](capabilities_registry.py), [`cymbal_capabilities_demo.py`](cymbal_capabilities_demo.py), [`skills/retail-decline-diagnosis/SKILL.md`](skills/retail-decline-diagnosis/SKILL.md), and [`tests/test_extending_capabilities.py`](tests/test_extending_capabilities.py).
5. **Local Verification**: Running the offline test suite and Cymbal capabilities demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for designing tools, secret hygiene, and versioned skills in new projects.

---

## 1. Tools vs. Skills at a Glance

```mermaid
flowchart LR
    DEF["Durable Agent (Global)"] --> T1["Built-in: code_execution, filesystem (always-on), google_search (opt-in -> annotations)"]
    DEF --> T2["MCP: mcp_server (name + url only; fresh token at interaction time)"]
    DEF --> T3["Local function (runs in host process)"]
    DEF --> SK["Mount /.agent/skills <- Regional Skill Registry (skill_versions pinned in prod)"]
```

- **Tools** are *executable actions* the model chooses to invoke during its reasoning loop. You declare what is permitted in `tools`; the model decides which tool to call, with what arguments, and in what order.
- **Skills** are *mounted directories* (`SKILL.md` plus optional scripts and reference files) that teach the agent standardized procedures, business thresholds, or report templates inside the sandbox.

---

## 2. The Three Kinds of Tools

### 1. Built-in Tools (Inside the Managed Sandbox)
- **Always-on (`code_execution`, `filesystem`):** Available inside the managed Linux sandbox with no extra setup so the agent can run Python/bash scripts and read/write files.
- **Opt-in (`google_search`, web-page reading):** Must be explicitly declared in `tools` when needed. When `google_search` runs, source citations are returned in a separate **`annotations`** block so your application preserves source provenance cleanly without polluting the primary answer text.

### 2. External Systems via MCP (`mcp_server`)
- Declared in the durable agent definition with `name` and `url` only:
  ```python
  {"type": "mcp_server", "name": "inventory", "url": "https://mcp.example/inventory"}
  ```
- **Why tokens are forbidden in the durable definition:** Auth tokens expire, rotate, and belong to specific callers. Never embed tokens or auth headers in the persistent agent config; pass fresh credentials **only at interaction runtime**.

### 3. Local Functions (Caller's Host Process)
- Defined in your own application code and registered with the SDK.
- **Multi-turn handoff:** The model emits a tool call request → your host process executes the function locally → your application returns the result on the next turn.
- **When to use it:** Keep logic as a local function whenever computation or private state/credentials must remain strictly inside your own host process rather than entering the managed sandbox or an external MCP server.

---

## 3. Skills & the Regional Skill Registry

A **skill** turns repeatable domain know-how (such as Cymbal Retail's SKU ranking script and stock-vs-demand thresholds) into a portable, versioned package rather than an ever-growing system prompt.

### Structure & Publishing Lifecycle
- Every skill directory requires a root **`SKILL.md`** file, and may include optional `scripts/`, `references/`, and `assets/` folders.
- **Publish flow:** Package the directory → base64-encode the bundle → submit creation to the Skill Registry.
- **Regional vs. Global Scope:** Agents and interactions are **global**, whereas Skill Registry resources live in a **specific region** (such as `us-central1`). Like agent creation, skill creation returns an **LRO** that you poll to completion.

### Discovery, Mounting & Version Pinning
- **Discovery:** The registry supports **ranked search** (matching natural-language requirements against skill names and descriptions) as well as **listing** all skills in a project/region.
- **Mounting:** Attach skills via `base_environment.sources` targeting `/.agent/skills`.
- **Production vs. Development Versioning (`skill_versions`):**
  - **Production:** Pin an explicit `.../skill_versions/v1` path so publishing `v2` cannot silently alter production behavior.
  - **Development:** Mount the unpinned `.../skills/<skill-name>` path so dev agents automatically pick up the latest published version.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder pairs a packaged retail skill with an offline tool-and-registry simulator:

1. **Packaged Retail Skill ([`skills/retail-decline-diagnosis/SKILL.md`](skills/retail-decline-diagnosis/SKILL.md)):**
   - Root `SKILL.md` defines the 4-step diagnosis procedure.
   - [`scripts/rank_declines.py`](skills/retail-decline-diagnosis/scripts/rank_declines.py) provides `top_declining_skus()` to sort products by `change_pct`.
   - [`references/thresholds.md`](skills/retail-decline-diagnosis/references/thresholds.md) documents `STOCK_PROBLEM` vs. `DEMAND_PROBLEM` vs. `MIXED_PROBLEM` criteria.
2. **Tools & Skill Registry Engine ([`capabilities_registry.py`](capabilities_registry.py)):**
   - `validate_tools_config()` enforces `ALWAYS_ON_TOOLS`, `OPT_IN_BUILTIN_TOOLS`, `"mcp_server"`, and `"local_function"`, rejecting any `mcp_server` entry containing `FORBIDDEN_DURABLE_MCP_KEYS` (`token`, `auth_token`, `headers`, `authorization`, `api_key`).
   - `run_opt_in_search()` enforces opt-in activation of `google_search` and returns citations in `"annotations"`.
   - `run_local_function_turn()` executes caller-owned functions in the host process and wraps the result for the next turn.
   - `package_skill_dir()` validates that `SKILL.md` exists and base64-encodes the directory; `RegionalSkillRegistry` requires a non-global region, publishes immutable versions (`v1`, `v2`, ...) via LRO (`create_skill` / `poll_operation`), ranks matches in `search()`, and distinguishes pinned `.../skill_versions/vN` mounts from unpinned latest mounts in `resolve_mount()`.
3. **End-to-End Demo ([`cymbal_capabilities_demo.py`](cymbal_capabilities_demo.py)):**
   - Packages `skills/retail-decline-diagnosis`, publishes `v1` to `us-central1` via LRO polling, validates all 3 tool kinds with runtime-only MCP auth, executes opt-in search + a local host function, and mounts the pinned `v1` skill at `/.agent/skills`.
4. **1-to-1 Gherkin Verification ([`tests/test_extending_capabilities.py`](tests/test_extending_capabilities.py) & [`specs/tools-and-skills.md`](specs/tools-and-skills.md)):**
   - Covers durable MCP token rejection, `google_search` `annotations` provenance, local host-process turn execution, `SKILL.md` + regional LRO publishing, and prod-pinned vs. dev-latest `skill_versions` resolution.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and capabilities demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the end-to-end capabilities demo:** `python cymbal_capabilities_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When extending a new agent with external systems and domain procedures, apply these five rules from day one:

1. **Pick the smallest tool boundary that fits:** Use sandbox built-ins (`code_execution`, `filesystem`) for data crunching, opt-in `google_search` when you need web provenance (`annotations`), `mcp_server` for shared remote APIs, and `local_function` for logic or secrets that must never leave your host process.
2. **Enforce secret-free durable agent definitions:** Validate tool declarations in CI or startup checks so expiring MCP tokens/headers are injected only at interaction runtime.
3. **Extract repeatable workflows out of prompts into `SKILL.md` bundles:** Put scripts, thresholds, and templates into versioned skill directories (`SKILL.md` + `scripts/` + `references/`) instead of bloating `system_instruction`.
4. **Pin `skill_versions` in production:** Track the latest unpinned skill path in dev/staging for fast iteration, and lock production configs to an immutable `.../skill_versions/vN` reference.
5. **Account for regional vs. global boundaries:** Remember that Skill Registry artifacts are regional (`us-central1`, etc.) even when your agent definitions and interactions are global, and verify packaging + LRO publishing with offline tests before deploying.
