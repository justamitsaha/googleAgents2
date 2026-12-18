# Spec: Scenario Generation, Agent Registry, and Case Specification

## 1. Background ("Why")

Hand-writing multi-turn evaluation datasets from scratch is slow and often misses the failure modes that emerge when real users communicate ambiguously, reveal details gradually across turns, or escalate urgent incidents. Conversely, evaluating historical **Traces / Sessions** only covers traffic you have already seen—it cannot probe an updated agent or new tool capabilities before release.

**Scenario generation** (`Simulate sessions` in the evaluation console, or `agents-cli eval dataset synthesize` in the CLI) bridges this gap by reading an agent's **instructions**, **tool definitions**, and **generation guidance** to synthesize candidate multi-turn evaluation cases aligned with the agent's actual capabilities.

Three deterministic boundaries must sit outside the LLM to keep evaluation trustworthy:
1. **Immutable Agent Registry Prerequisite:** Simulation must target a frozen `AgentVersion` snapshot (`instructions + tools + model`). Blocking execution when zero versions are registered—and forbidding in-place mutation or silent overwrites—guarantees that `v1` vs. `v2` comparisons run against identical, reproducible agent configurations.
2. **Strict Prompt vs. Plan Isolation:** Each generated case splits into a visible `starting_prompt` (sent to the evaluated agent) and a hidden `conversation_plan` (given solely to the User Simulator). Leaking the plan to the agent would invalidate multi-turn disambiguation tests.
3. **Human-Editable Configuration Table:** Generated cases are starting candidates, not locked truth. Teams must be able to refine a `conversation_plan`, keep existing rows intact, and append manual compliance/edge cases before running cross-version comparisons.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Reg["Agent Registry<br/>Immutable Snapshot: Instructions + Tools + Model"] -->|"Required Baseline Target"| Gen["Scenario Generator<br/>Simulate Sessions Option"]
    Guidance["Generation Guidance<br/>Edge Cases & Target Behaviors"] --> Gen
    Gen --> Table["Configuration Table<br/>Starting Prompt + Hidden Conversation Plan + Agent Data"]
    Manual["Edit / Add Manual Cases"] --> Table
    Table --> Sim["Multi-Turn Simulation<br/>Agent Sees Only Starting Prompt"]
    Reg -->|"v1 vs v2 Snapshot"| Sim
```

---

## 3. Pinned Versions & Dependencies

- **Python:** `>=3.11` (the offline reference implementation uses only the Python standard library: `dataclasses`, `json`, `unittest`)
- **ADK Runtime (live integration):** `google-adk >=2.0.0`
- **CLI Evaluation Tooling (live integration):** `google-agents-cli >=1.18.0` (`agents-cli eval dataset synthesize`, `agents-cli eval grade`)
- **Offline Execution Guarantee:** All classes in `scenario_generator.py`, `scenario_generation_demo.py`, and `tests/test_scenario_generator.py` execute deterministically offline with zero network calls or API credentials.

---

## 4. Technical Design

### Component Contracts & Invariants

1. **`AgentVersion` (`@dataclass(frozen=True)`)**
   - Fields: `version_id: str`, `instructions: str`, `tools: tuple[str, ...]`, `model: str = "gemini-2.5-pro"`.
   - Invariant: Frozen dataclass prevents post-registration mutation (`FrozenInstanceError` on attribute assignment).

2. **`AgentRegistry`**
   - `register_version(version: AgentVersion) -> AgentVersion`: Stores `version` keyed by `version_id`. Raises `ValueError` if `version_id` is already registered.
   - `get_version(version_id: str) -> AgentVersion`: Returns the registered snapshot or raises `RuntimeError` if `version_id` is missing.
   - `require_any_version() -> None`: Raises `RuntimeError` if zero versions are registered.

3. **`GeneratedEvalCase` (`@dataclass(frozen=True)`)**
   - Fields: `case_id: str`, `scenario_name: str`, `starting_prompt: str`, `conversation_plan: str`, `agent_data: tuple[str, ...] = ()`.
   - `agent_initial_message() -> dict[str, object]`: Returns `{"case_id": self.case_id, "user_message": self.starting_prompt}`. Never includes `conversation_plan`.
   - `simulator_script() -> dict[str, str]`: Returns `{"case_id": self.case_id, "conversation_plan": self.conversation_plan}` exclusively for the User Simulator.

4. **`ScenarioGenerator(registry: AgentRegistry)`**
   - `generate_candidates(*, version_id: str, generation_guidance: str) -> list[GeneratedEvalCase]`:
     - Enforces `registry.require_any_version()` and resolves `registry.get_version(version_id)`.
     - Matches `generation_guidance` (case-insensitive) and `version.tools` to synthesize up to three canonical support triage cases:
       - `gen_vague_instance`: triggered by `"disambiguat"`, `"vague"`, or tool `"lookup_resource"` (`agent_data=()`).
       - `gen_cloud_sql`: triggered by `"database"`, `"sql"`, or tool `"get_logs"` (`agent_data=()`).
       - `gen_gke_outage`: triggered by `"outage"`, `"gke"`, or tool `"check_status"` (`agent_data=("invoke_lookup_resource", "result_lookup_resource", "invoke_check_status")`).

5. **`EvaluationConfigTable(cases: list[GeneratedEvalCase] | None = None)`**
   - `edit_case(case_id: str, *, starting_prompt: str | None = None, conversation_plan: str | None = None) -> GeneratedEvalCase`: Updates specified fields via `dataclasses.replace`; raises `KeyError` if `case_id` is absent.
   - `add_manual_case(case: GeneratedEvalCase) -> None`: Appends or updates a case row by `case.case_id` without disturbing existing rows.
   - `list_cases() -> tuple[GeneratedEvalCase, ...]`: Returns all rows in insertion order.

6. **`compare_agent_versions(registry: AgentRegistry, table: EvaluationConfigTable, *, baseline_version_id: str, candidate_version_id: str) -> dict[str, object]`**
   - Requires non-empty registry and resolves both frozen snapshots.
   - Evaluates every case in `table.list_cases()` deterministically against `version.instructions` and `version.tools`:
     - Disambiguation / vague cases require `"ask clarifying"` in `instructions` and `"lookup_resource"` in `tools`.
     - Cloud SQL / database cases require `"get_logs"` in `tools`.
     - GKE / outage cases require `"check_status"` and `"lookup_resource"` in `tools`.
     - Other/manual cases require `"escalate"` or `"ask clarifying"` in `instructions`.
   - Returns `{"case_count": int, baseline_version_id: float, candidate_version_id: float, "delta": float}` with pass rates rounded to 4 decimal places.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Scenario Generation, Agent Registry Snapshots, and Eval Case Specifications

  Scenario: Simulation requires at least one frozen Agent Registry version snapshot
    Given an empty AgentRegistry with zero registered versions
    When attempting to generate or run a scenario simulation
    Then RuntimeError blocks execution until an immutable AgentVersion is registered

  Scenario: Scenario generator synthesizes cases from agent tools, instructions, and guidance
    Given an AgentVersion with lookup_resource and check_status tools and outage/disambiguation guidance
    When ScenarioGenerator generates candidate cases
    Then produced cases exercise vague instance disambiguation, Cloud SQL log routing, and GKE escalation

  Scenario: Generated case hides conversation_plan from the evaluated agent turn view
    Given a GeneratedEvalCase containing a starting_prompt and a hidden conversation_plan
    When inspecting the initial agent view versus the User Simulator view
    Then the agent receives only starting_prompt while conversation_plan remains strictly hidden

  Scenario: Configuration table allows editing generated cases and appending manual cases
    Given a populated EvaluationConfigTable
    When updating an existing conversation_plan and adding a custom compliance edge case
    Then edits persist cleanly without losing other generated rows

  Scenario: Registered versions v1 and v2 execute comparably on identical generated cases
    Given frozen versions v1 (initial) and v2 (improved clarification instruction) in AgentRegistry
    When comparing v1 vs v2 across the same Configuration table cases
    Then both versions execute deterministically and v2 improves pass_rate over v1
```
