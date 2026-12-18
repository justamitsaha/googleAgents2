# Manage Data Persistence in Gemini Platform

## Purpose of This Document

In-memory Python dictionaries work while developing on your laptop, but the moment an agent restarts, scales horizontally, or serves returning users across sessions, all conversation history and learned preferences vanish. Building your own database schemas, background LLM fact-extractors, vector indexes, and skill stores from scratch pulls engineering focus away from agent behavior.

**The purpose of this document** is to explain how the Gemini platform's three managed persistence services—**Sessions**, **Memory Bank**, and **Skill Registry**—work together inside **Agent Runtime**, walk through the **6-step Sessions + Memory Bank lifecycle**, and show how ADK automates that loop while still allowing direct API access—all modeled and verified offline in this folder.

### What This Document Covers
1. **The Three Managed Persistence Services**: Roles of Agent Platform Sessions, Memory Bank, and Skill Registry, plus ADK automatic integration vs. direct API usage.
2. **The 6-Step Sessions + Memory Bank Loop**: `RetrieveMemories` → `CreateSession` → `ListEvents` → `AppendEvent` → `GenerateMemories` + `CreateMemory`.
3. **Agent Runtime Infrastructure & Deployment Workflow**: Managed scaling, custom container build scripts, compute/storage binding, and deploy/query/delete lifecycle.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`platform_persistence.py`](platform_persistence.py), [`configs/runtime_deployment.json`](configs/runtime_deployment.json), [`runtime_persistence_demo.py`](runtime_persistence_demo.py), and [`tests/test_platform_data_persistence.py`](tests/test_platform_data_persistence.py).
5. **Local Verification**: Running the offline test suite and runtime persistence demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for adopting managed persistence cleanly in new agent deployments.

---

## 1. Core Persistence Services on Gemini Platform

```mermaid
flowchart LR
    User([User / Client App]) -->|API Request| Runtime[Agent Runtime\nCustom Container + Compute/Storage]
    subgraph ADK[Deployed ADK Agent]
        PromptBuilder[Prompt Assembler]
        ToolExec[Tool & Skill Executor]
    end
    Runtime --> ADK
    PromptBuilder -->|1. RetrieveMemories\nall or similarity| MB[(Memory Bank\nLLM Extraction + Managed Store)]
    ADK -->|2. CreateSession with user_id| Sess[(Agent Platform Sessions\nSessionEvents)]
    PromptBuilder -->|3. ListEvents| Sess
    ADK -->|4. AppendEvent| Sess
    Sess -->|5. GenerateMemories\ninterval / end-of-turn| MB
    ToolExec -->|6. CreateMemory\nmemory-as-a-tool| MB
    ToolExec -->|Discover / Load Skill| SR[(Skill Registry\nInstructions + Code + Docs)]
```

1. **Agent Platform Sessions:** Maintains an ordered interaction history (`SessionEvents`) between user, agent, and tools. It serves as the source of truth for short-term context and downstream memory extraction.
   - **ADK integration:** Once deployed to Gemini platform, ADK handles session creation, event logging, and retrieval automatically.
   - **Direct API:** Non-ADK clients or custom orchestrators can still call Sessions API endpoints directly.
2. **Memory Bank:** Generates, refines, stores, and retrieves personalized long-term facts across sessions using LLM-based fact extraction/consolidation and managed per-user indexing.
3. **Skill Registry:** Private, low-latency repository of self-contained skill packages (instructions, executable code, and docs) enabling dynamic capability discovery by user intent.

---

## 2. Six-Step Sessions + Memory Bank Loop

Every conversation turn coordinates short-term session events with long-term memories in six clear steps:

1. **`RetrieveMemories`:** Load saved long-term facts for the user—either **all** stored memories (`mode="all"`) or **top relevant** matches via similarity search (`mode="similarity"`)—and inject them into the active prompt.
2. **`CreateSession`:** Open a scoped conversation container at session start. **`user_id` is mandatory** so extracted memories bind cleanly to the right user.
3. **`ListEvents`:** Fetch ordered `SessionEvents` from the active session to assemble short-term conversation context.
4. **`AppendEvent`:** Record each user message, tool action, and agent response as `SessionEvents` for both immediate turn continuity and later memory extraction.
5. **`GenerateMemories`:** Triggered at defined intervals (such as end of turn); automatically extracts and deduplicates durable facts from `SessionEvents` into Memory Bank for current and future sessions.
6. **`CreateMemory` *(memory-as-a-tool)*:** Lets the agent write explicit facts directly into Memory Bank whenever deterministic control over *what* gets saved is required.

---

## 3. Agent Runtime & Standard Deployment Workflow

**Agent Runtime** is the managed execution layer where deployed ADK agents run with native bindings to `Sessions`, `Memory Bank`, and `Skill Registry`. Its core capabilities can be used individually or combined:
- **Managed deployment & scaling:** End-to-end deployment, lifecycle management, and autoscaling without manual infrastructure ops.
- **Custom container images:** Customize runtime containers with build-time installation scripts for OS packages and system dependencies (see [`configs/runtime_deployment.json`](configs/runtime_deployment.json)).
- **Integrated resource allocation:** Bind CPU, memory, and persistent storage directly to the Agent Runtime instance.

### Standard 5-Step Workflow
1. **Project & SDK setup:** Configure your Google project and install the latest Agent Platform SDK for Python.
2. **Develop agent:** Structure an ADK agent for Agent Runtime execution and persistence bindings.
3. **Deploy to runtime:** Package (including any custom container build script and resource allocations) and deploy.
4. **Query deployed agent:** Send API requests; ADK + Agent Runtime manage `Sessions`, `Memory Bank`, and `Skill Registry` persistence automatically across turns.
5. **Manage & delete:** Inspect, update, or delete deployed agent instances when no longer needed.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models all three persistence services and the Agent Runtime deployment lifecycle offline:

1. **Runtime Deployment Config ([`configs/runtime_deployment.json`](configs/runtime_deployment.json)):**
   - Specifies `project_id`, `location`, `agent_id`, `container_spec` (`base_image`, `build_install_script` installing `jq`, `sqlite3`, and `google-cloud-aiplatform>=1.80.0`), and `resources` (`cpu_cores`, `memory_gb`, `persistent_storage_gb`, autoscaling bounds).
2. **Persistence & Runtime Services ([`platform_persistence.py`](platform_persistence.py)):**
   - `SessionsService` enforces non-empty `user_id` on `create_session()`, appends chronological `SessionEvent`s, and exposes `list_events()`.
   - `MemoryBankService` implements `create_memory()` (deduplicating identical facts while incrementing `revision`), `retrieve_memories(mode="all" | "similarity")`, and `generate_memories()` from `SessionEvents`.
   - `SkillRegistryService` registers `SkillPackage`s and matches them by intent via `discover_skills()`.
   - `AgentRuntimeService` deploys `ADKAgentApp` (`deploy_agent`), runs the full 6-step persistence loop (`query_agent`), and supports `list_agents`, `get_agent`, and `delete_agent`.
3. **Cross-Session & Direct API Demo ([`runtime_persistence_demo.py`](runtime_persistence_demo.py)):**
   - Deploys `support-concierge`, auto-extracts `"Billing currency is EUR"` in Session 1 (`turn1`), saves `"Primary escalation contact is platform-ops@cymbal.example"` explicitly via `"Remember: ..."` (`turn2`), automatically injects the EUR currency preference and discovers `invoice-lookup` in brand-new Session 2 (`turn3`), tests direct `SessionsService` calls outside ADK, and cleans up via `delete_agent`.
4. **1-to-1 Gherkin Verification ([`tests/test_platform_data_persistence.py`](tests/test_platform_data_persistence.py) & [`specs/platform-data-persistence.md`](specs/platform-data-persistence.md)):**
   - Verifies required `user_id` + chronological `SessionEvents`, `all` vs. `similarity` memory retrieval, deduplicated `GenerateMemories` vs. `explicit_tool` `CreateMemory`, ADK cross-session continuity + direct API usage, and `deploy` → `query` → `delete` lifecycle.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and runtime persistence demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the Agent Runtime persistence demo:** `python runtime_persistence_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When adding managed persistence to a new ADK or Gemini Platform project:

1. **Always require `user_id` when opening a session:** Never create anonymous sessions if you expect Memory Bank to personalize future visits for that user.
2. **Pair automated extraction with an explicit memory tool:** Use `GenerateMemories` at turn/session intervals for natural preferences, and expose `CreateMemory` when users or workflows issue explicit *"remember this"* commands.
3. **Choose `similarity` retrieval as memories grow:** Use `mode="all"` only for small, fixed user profiles; switch to `mode="similarity"` once user memories span many topics.
4. **Version container scripts & resource allocations in config:** Keep `base_image`, `build_install_script`, and CPU/memory/storage settings in a checked-in config file (like `configs/runtime_deployment.json`).
5. **Test cross-session recall & cleanup offline:** Verify Session 1 → Memory Bank → Session 2 personalization and `delete_agent` teardown in `unittest` before deploying to Agent Runtime.
