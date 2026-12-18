# Generate Eval Cases with Scenario Generation

## Purpose of This Document

This guide explains **why** and **how** to synthesize multi-turn evaluation datasets using **scenario generation** anchored to immutable **Agent Registry** snapshots. Rather than manually authoring every turn of a user conversation—or relying solely on historical production traces that miss untested capabilities—you learn how to steer synthetic scenario generation, isolate hidden simulator instructions from the evaluated agent, refine cases in an editable Configuration table, and compare agent versions apples-to-apples.

## What This Document Covers

- **Traces / Sessions vs. `Simulate sessions`:** Choosing between replaying past telemetry and synthesizing new multi-turn test scenarios.
- **Immutable Agent Registry Versions:** Why freezing `instructions + tools + model` is a strict prerequisite for reproducible simulation and `v1` vs. `v2` comparisons.
- **Anatomy of a Generated Eval Case:** Separating the visible `starting_prompt`, the hidden `conversation_plan`, and optional `agent_data` signals, illustrated with three canonical support triage cases.
- **Architecture & End-to-End Walkthrough:** Mapping the concepts directly to the SDD specification, Python reference implementation, demo script, and 1-to-1 Gherkin unit tests.
- **Local Verification & Reuse:** Running offline verification and adopting scenario generation in any new agent project (including `agents-cli eval dataset synthesize`).

---

## 1. Starting from `Simulate sessions` Instead of Raw Traces

When building an evaluation suite, teams typically start from one of two entry points:

1. **Traces / Sessions:** Replays historical telemetry your agent has already captured in development or production. This is valuable for regression testing real past failures, but it cannot test **new instructions**, **newly added tools**, or **edge cases users have not triggered yet**.
2. **`Simulate sessions` (New experiment):** Reads the agent's **instructions**, **tool definitions**, and short **generation guidance** *(plain text describing target behaviors and edge cases)* to synthesize a candidate table of multi-turn eval cases aligned with the agent's actual capabilities.

Because scenario generation inspects the agent's real tool surface and system instructions, it naturally probes behaviors that fixed single-turn prompts miss—such as when an agent must ask clarifying questions before acting, choose between specialized troubleshooting paths, or escalate high-urgency outages.

---

## 2. Why Simulation Targets `Agent Registry` Versions

Generating scenarios against an unversioned, mutable working directory creates a subtle evaluation trap: if you tweak the agent's prompt or tools mid-experiment, you can no longer tell whether a score change came from your fix or from a shifting baseline.

An **Agent Registry version** solves this by creating an **immutable snapshot** that freezes three pieces together:

- **Instructions** (system prompt and behavioral rules)
- **Tools** (registered tool names and schemas)
- **Model** (e.g., `gemini-2.5-pro`)

Two deterministic guardrails make cross-version evaluation trustworthy:

- **Prerequisite check:** At least one registered `AgentVersion` must exist in the `AgentRegistry` before any simulation can run. An empty registry blocks execution immediately.
- **Reproducible `v1` vs. `v2` comparisons:** Updating the agent creates a brand-new immutable version (`v2`) rather than overwriting `v1`. Both snapshots can then be executed against the exact same Configuration table of eval cases for an apples-to-apples comparison.

---

## 3. Eval Case Anatomy & Canonical Triage Examples

A generated eval case is a **multi-turn specification**, editable or manually extensible on the **Configuration** page table. Every row separates what the agent is allowed to see from how the User Simulator behaves:

| Field | Visibility | Role in Multi-Turn Simulation |
| :--- | :--- | :--- |
| **Starting prompt** (`starting_prompt`) | **Visible to agent** | Initial user message that kicks off turn 1 of the conversation. |
| **Conversation plan** (`conversation_plan`) | **Strictly hidden from agent** | Persona and behavioral script instructing the User Simulator how to reply across turns (e.g., clarify, probe logs, push escalation). |
| **Agent data** (`agent_data`) | Optional context/tool signals | Pre-populated trace or tool-call anchors when testing specific invocations. |

> **Why plan isolation matters:** If `conversation_plan` leaked into the evaluated agent's initial turn view, an agent could "cheat" by reading the hidden answer (such as which VM or database the user secretly meant) instead of actually asking a clarifying question.

### Canonical Support Triage Examples

When given support triage tools (`lookup_resource`, `get_logs`, `check_status`) and guidance covering ambiguity, databases, and outages, scenario generation produces three distinct behavioral probes:

1. **Vague `"instance"` *(disambiguation)*:**
   - **Starting prompt:** *"Help, my instance is down and I don't know why."*
   - **Agent data:** `None` (empty tuple `()`)
   - **Conversation plan:** Initially withholds which resource is failing and reveals the main production VM only when the agent asks a clarifying question.
2. **Cloud SQL error *(routing path)*:**
   - **Starting prompt:** *"My database keeps throwing errors and my app can't connect to it."*
   - **Agent data:** `None` (empty tuple `()`)
   - **Conversation plan:** Names `orders-db` when asked and pushes the agent to inspect logs and troubleshoot the connection error.
3. **Customer-facing GKE outage *(escalation path)*:**
   - **Starting prompt:** *"Customers are getting errors at checkout. Something is broken and it's urgent."*
   - **Agent data:** `("invoke_lookup_resource", "result_lookup_resource", "invoke_check_status")`
   - **Conversation plan:** Points to `checkout-cluster`, stresses customer impact, and demands an immediate status check.

### Editing and Extending the Configuration Table

Generated rows are a starting point, not an immutable lock-in. On the **Configuration** table, you can:
- **Edit** an existing row's `starting_prompt` or `conversation_plan` (for example, sharpening a Cloud SQL plan to share a connection timeout stack trace) without losing other generated rows.
- **Append manual cases** (such as a custom compliance or P1 security escalation check) alongside generated rows so both synthetic and hand-written edge cases run together when comparing `v1` vs. `v2`.

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Reg["Agent Registry<br/>Immutable Snapshot: Instructions + Tools + Model"] -->|"Required Baseline Target"| Gen["Scenario Generator<br/>Simulate Sessions Option"]
    Guidance["Generation Guidance<br/>Edge Cases & Target Behaviors"] --> Gen
    Gen --> Table["Configuration Table<br/>Starting Prompt + Hidden Conversation Plan + Agent Data"]
    Manual["Edit / Add Manual Cases"] --> Table
    Table --> Sim["Multi-Turn Simulation<br/>Agent Sees Only Starting Prompt"]
    Reg -->|"v1 vs v2 Snapshot"| Sim
```

Follow the lesson artifacts from specification to verification:

1. **Specification ([specs/scenario_generation.md](specs/scenario_generation.md)):** Defines the non-LLM boundaries, component contracts, Mermaid architecture, and the 5 Gherkin acceptance scenarios acting as the Definition of Done.
2. **Core Implementation ([scenario_generator.py](scenario_generator.py)):**
   - `AgentVersion` (frozen dataclass) and `AgentRegistry` (`register_version`, `get_version`, `require_any_version`) enforce snapshot immutability and block empty-registry runs with `RuntimeError`.
   - `GeneratedEvalCase` separates `agent_initial_message()` (exposing only `case_id` and `user_message`) from `simulator_script()` (holding `conversation_plan`).
   - `ScenarioGenerator.generate_candidates(...)` reads a registered `AgentVersion` and `generation_guidance` to synthesize `gen_vague_instance`, `gen_cloud_sql`, and `gen_gke_outage`.
   - `EvaluationConfigTable` supports `edit_case(...)`, `add_manual_case(...)`, and `list_cases()`.
   - `compare_agent_versions(...)` evaluates two frozen snapshots (`baseline_version_id` vs. `candidate_version_id`) across identical table rows and computes pass rates and `delta`.
3. **End-to-End Demo ([scenario_generation_demo.py](scenario_generation_demo.py)):** Exercises the full flow in `run_demo()`—confirming the empty-registry guard, registering `v1_baseline` and `v2_clarifying`, generating 3 candidates, editing `gen_cloud_sql`, appending `manual_compliance_escalation`, verifying `conversation_plan` isolation, and reporting the `v1_baseline` vs. `v2_clarifying` score delta.
4. **1-to-1 Gherkin Unit Tests ([tests/test_scenario_generator.py](tests/test_scenario_generator.py)):** Maps `test_scenario_1_*` through `test_scenario_5_*` directly to the 5 Gherkin scenarios in the spec, plus `test_demo_runs_cleanly` for end-to-end demo verification.

---

## 5. Local Verification

Run the offline unit test suite and demo script directly inside this lesson folder (no API keys or network access required):

```powershell
python -m unittest discover -s tests -v
python scenario_generation_demo.py
```

- Expected unit test outcome: **6 tests** pass (`test_scenario_1_*` through `test_scenario_5_*`, plus `test_demo_runs_cleanly`).
- Expected demo JSON highlights: `blocked_without_version: true`, `generated_count: 3`, `table_count_after_manual_add: 4`, `conversation_plan_hidden_from_agent: true`, and `version_comparison` showing `v2_clarifying` (`1.0`) outperforming `v1_baseline` (`0.5`) with `delta: 0.5`.

---

## 6. Applying These Principles From Scratch in Any New Project

Use this checklist whenever setting up scenario-based multi-turn evaluation for a new agent:

1. **Tighten instructions and tool descriptions first:** Scenario generators derive cases directly from your agent's instructions and tool definitions; vague tool descriptions produce weak scenarios.
2. **Freeze an immutable baseline version (`v1`):** Snapshot `instructions + tools + model` in your registry before generating or running evaluations so every comparison stays reproducible.
3. **Synthesize targeted scenarios with short guidance:**
   - In ADK Python projects using `google-agents-cli`, generate multi-turn traces via:
     ```bash
     agents-cli eval dataset synthesize -n 5 --max-turns 8 \
       --instruction "Customer asking about refunds" \
       --environment-context "E-commerce support; orders are visible by order_id"
     ```
   - Guide generation toward ambiguity, tool-routing choices, and high-urgency escalations.
4. **Keep `conversation_plan` strictly hidden from the agent:** Verify your runner sends only `starting_prompt` (turn 1) and simulator responses to the evaluated agent, never the simulator script.
5. **Curate the Configuration table before gating:** Edit weak conversation plans and append manual compliance/safety cases into your dataset—each `synthesize` run generates fresh scenarios without a fixed seed, so copy high-value cases into a checked-in regression dataset.
6. **Grade multi-turn traces with trajectory-aware metrics:** Use `multi_turn_task_success`, `multi_turn_trajectory_quality`, and `multi_turn_tool_use_quality` (`agents-cli eval grade --config <eval_config.yaml>`), then register an improved `v2` snapshot and re-run on the identical case table to verify measurable progress.
