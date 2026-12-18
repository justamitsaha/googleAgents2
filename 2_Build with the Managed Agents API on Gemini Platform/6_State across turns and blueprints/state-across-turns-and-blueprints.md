# State Across Turns and Reusable Agent Blueprints

## Purpose of This Document

Multi-turn analytical agents fail in subtle ways when developers assume "passing the previous conversation ID" automatically preserves files on disk—or when teams copy-paste entire agent implementations just to swap a data mount or MCP server.

**The purpose of this document** is to clarify how **multi-turn state** works across **two independent continuity handles** (`previous_interaction_id` and `environment`), how **three nested state scopes** (`Environment` → `Interaction` → `Iteration`) govern what persists versus what resets, and how a single agent codebase can produce five specialized **blueprints** simply by varying `sources` and `tools`.

### What This Document Covers
1. **Two Independent Continuity Handles**: Why `previous_interaction_id` preserves dialogue while `environment` preserves sandbox files—and what breaks when you forget `env_id`.
2. **The Three Nested State Scopes**: Understanding Environment, Interaction, and Iteration lifetimes.
3. **One Codebase, Many Blueprints**: Deriving `data_grounded`, `single_skill`, `mcp_integrated`, `skill_library`, and `composite` agents by changing only `sources` and `tools`.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`state_and_blueprints.py`](state_and_blueprints.py), [`blueprints_demo.py`](blueprints_demo.py), and [`tests/test_state_and_blueprints.py`](tests/test_state_and_blueprints.py).
5. **Local Verification**: Running the offline tests and multi-turn demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for managing turn handles and composable agent blueprints in any project.

---

## 1. Maintaining State Across Turns: Two Independent Handles

By default, every `interactions.create(...)` call starts with a **blank conversation** and an **empty sandbox**. To continue multi-turn work cleanly, you must pass **both** handles from Turn 1 into Turn 2:

```python
client.interactions.create(
    agent=AGENT,
    input=followup,
    previous_interaction_id=prev_id,   # continue conversation dialogue
    environment=env_id,                # reuse sandbox workspace & files
    background=True,
    store=True,
)
```

- **`previous_interaction_id` (Conversation Continuity):** Restores earlier dialogue turns—prior answers, SKUs identified, and reasoning context.
- **`environment` / `env_id` (Workspace Continuity):** Re-attaches to the same managed Linux sandbox, keeping mounted data, installed skills, and intermediate files created on Turn 1.

> **Gotcha:** Passing `previous_interaction_id` while omitting `environment` (or passing a fresh one) preserves the chat history, **but silently spins up a brand-new empty sandbox**—discarding Turn 1's files on disk and re-paying container provisioning cost.

---

## 2. The Three Nested State Scopes

Understanding *when* state resets versus persists helps you place intermediate data in the right layer:

```mermaid
flowchart TB
    subgraph ENV["Environment Scope (Persists across runs via env_id)"]
        subgraph INT1["Interaction 1 (run_1)"]
            IT1["Iteration 1: transient context resets per step"] --> IT2["Iteration 2: reads/writes sandbox files"]
        end
        subgraph INT2["Interaction 2 (previous_interaction_id=run_1, environment=env_id)"]
            IT3["Retains Turn 1 dialogue + Turn 1 sandbox files (0 extra provisioning)"]
        end
    end
```

| Scope | Lifetime | What Persists vs. Resets |
|---|---|---|
| **Environment scope** *(outer)* | Across multiple interaction runs (when `env_id` is reused) | Entire sandbox workspace, installed tools/packages, and saved files persist. |
| **Interaction scope** *(middle)* | One execution run (`interactions.create`) | Dialogue turn + files written during the run remain visible across every iteration of that run. |
| **Iteration scope** *(inner)* | One reason-act step inside the loop | Transient per-step working context resets on each iteration, while reading/writing shared files inside the sandbox. |

---

## 3. One Codebase, Many Blueprints

Instead of writing five separate agent services for different departments or tasks, keep the core agent definition constant (`base_agent`, `description`, and `system_instruction`) and vary **only two configuration fields**:
1. **`sources`** — which GCS datasets or Skill Registry skills are mounted.
2. **`tools`** — which built-in, MCP, or local tools are enabled.

Guided by one design question—***"What does this agent need to reach?"***—you can derive five reusable blueprint archetypes from the exact same codebase:

| Blueprint Variant | `sources` | `tools` | Purpose |
|---|---|---|---|
| **Data-grounded** | GCS data mount | Built-in (`code_execution`, `filesystem`) | Analyze stored datasets deterministically. |
| **Single-skill** | One packaged skill mount | Built-in | Execute one standardized domain procedure. |
| **System-integrated** | None (or minimal) | Built-in + MCP server(s) | Query live external APIs (e.g., inventory). |
| **Skill library** | Multiple skill mounts | Built-in | Handle diverse tasks using mounted procedure modules. |
| **Composite** | Data + multiple skills | Built-in + MCP server(s) | End-to-end analysis combining data, skills, and live APIs—**no special composite flag**, just longer `sources` and `tools` lists. |

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models nested state scopes and blueprint derivation in pure Python:

1. **Nested State & Blueprint Factory ([`state_and_blueprints.py`](state_and_blueprints.py)):**
   - `EnvironmentWorkspace` models the outer scope (`env_id` + persisted `files`).
   - `IterationState` models the inner scope (`transient_scratch`, recreated fresh on every loop step inside `StatefulDataPlane.create()`).
   - `StatefulDataPlane` tracks `_environments` and `_conversations` independently, incrementing `provision_count` whenever `environment=None` forces a fresh sandbox.
   - `AgentBlueprintFactory.build(variant)` holds `base_agent`, `description`, and `system_instruction` constant while deriving all 5 variants (`data_grounded`, `single_skill`, `mcp_integrated`, `skill_library`, `composite`) solely by varying `sources` and `tools`.
2. **Multi-Turn Demo ([`blueprints_demo.py`](blueprints_demo.py)):**
   - `cymbal_multi_turn_stepper()` proves that `IterationState.transient_scratch` is empty on every step (`had_prior_scratch == False`) while `"top5_declines.json"` written in Iteration 1 is readable in Iteration 2 and Turn 2.
   - Contrasts Turn 2 with `environment=turn1.environment` (reuses `top5_declines.json`, `provision_count=1`) against Turn 2 with `environment=None` (creates a second sandbox, misses the file).
3. **1-to-1 Gherkin Verification ([`tests/test_state_and_blueprints.py`](tests/test_state_and_blueprints.py) & [`specs/state-and-blueprints.md`](specs/state-and-blueprints.md)):**
   - Tests reusing both handles, omitting `environment`, per-iteration scratch reset vs. file persistence, and deriving all 5 blueprint variants from one core.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and multi-turn/blueprint demo:
- **Run all 4 tests:** `python -m unittest discover -s tests -v`
- **Run the multi-turn + blueprint demo:** `python blueprints_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When building multi-turn or multi-variant agents in any brand-new project:

1. **Store `(last_interaction_id, env_id)` together in your session state:** Whenever a user starts a conversation thread, persist *both* handles so Turn 2+ reuses both dialogue history and the provisioned sandbox.
2. **Never store critical multi-step state solely in per-step memory:** Write intermediate artifacts (ranked SKUs, cleaned CSVs, drafts) to files inside the sandbox workspace so later iterations and follow-up turns can read them reliably.
3. **Design one parameterized agent factory instead of duplicating repos:** Keep your agent harness and core prompt reusable, and express specialized agents as declarative `sources` + `tools` configs.
4. **Test the "forgot `env_id`" regression offline:** Include unit tests confirming both handles are propagated across turns and that each blueprint variant carries only the `sources` and `tools` it actually needs to reach.
