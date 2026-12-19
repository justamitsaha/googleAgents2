# Model Upgrades for AI Agents

## Purpose of This Document

Upgrading a standalone single-turn prompt mostly shifts phrasing or style; upgrading the foundation model inside a multi-turn **AI agent** can silently break planning loops, tool ordering, and safety validations even when single-turn benchmarks look stronger. This guide explains **why agentic architectures magnify tiny reasoning shifts**, breaks down the **two cultures of testing** (deterministic Software Engineering SDLC vs. statistical ML Evaluation) that converge inside a complex **agentic testing harness**, and outlines what infrastructure and state isolation are required *before* tuning prompts across a model upgrade.

## What This Document Covers

1. **Why Agentic Systems Amplify Model Upgrade Shifts:** Moving from isolated prompt scores to multi-turn trajectory, planning, and tool-validation testing.
2. **The Two Cultures of Testing (`SDLC` vs. `ML Evals` vs. `Agentic Harnesses`):** Why agents require both prod-like per-case stateful environments and bulk statistical evaluation rigor.
3. **Harness Engineering Prerequisites & Architecture:** Isolating state, dependencies, and tool sandboxes per evaluation case before prompt optimization begins.
4. **Alignment With `agents-cli eval` & ADK 2.0 (`google-agents-cli-eval` & `adk-eval`):** Handling session isolation, HITL pauses (`RequestInput`), and semantic trajectory metrics cleanly.
5. **Applying These Principles From Scratch in Any New Project:** Concrete steps to stand up an upgrade-ready agent evaluation harness before touching model versions.

---

## 1. Agent Sensitivity to Model Upgrades

In a single-turn completion, a subtle reasoning shift affects one reply. Inside an AI agent running tools and branching logic across turns, that same tiny shift compounds across the trajectory—impacting **routing, multi-turn planning, tool selection, and guardrail checks**:

- **Evaluate complete trajectories, not isolated turns:** A model upgrade must be verified end-to-end across `user prompt -> planning -> tool call sequence -> tool outputs -> final response`, not by grading single prompts in isolation.
- **Expect planning and ordering shifts:** Stronger reasoning models may legitimately invoke tools in a different order—or dangerously **skip a validation step** (such as a pre-write check or user clarification) unless explicitly guarded and tested.
- **Test tools both ways:** Verify every tool contract **in isolation** (unit/schema checks) *and* **inside full multi-turn trajectories**.

---

## 2. The Two Cultures of Software Testing

Evaluating agents is uniquely demanding because it forces two historically separate engineering disciplines into one workflow:

- **Traditional Software Development Life Cycle (SDLC):** Focuses on deterministic, user-journey-specific checks running inside stateful, production-like environments with real integration dependencies.
- **Predictive ML & Simple GenAI Evaluation:** Focuses on batch offline scoring over large, statistically valid datasets with clean data quality constraints and repeated per-case metrics.

AI agents inherit the strictest requirements of **both** cultures simultaneously:

| Dimension | Deterministic SDLC Testing | Predictive ML / Simple GenAI Evals | Complex Agentic Harness *("Worst of Both Worlds")* |
| :--- | :--- | :--- | :--- |
| **Data & test case requirements** | Complex, user-journey and input-specific criteria; flexible data quality constraints; small set of predetermined cases. | Simple, repeated criteria per case (evaluation metrics); strict data quality, coverage, and statistical validity rules. | **Both:** Complex user-journey-specific criteria **AND** strict data quality, coverage, and statistical validity constraints. |
| **Environment & execution requirements** | Production-like integration constraints and dependencies; requires an online, **stateful** environment. | Zero integration constraints; minimal dependencies; runs easily in **offline batches** over bulk inference infra. | **Both:** Production-like integrations and dependencies, **one isolated stateful environment per individual test case**, plus **bulk inference infrastructure**. |

Because setting up isolated, prod-like stateful sandboxes across bulk eval runs requires substantial engineering work, **building the baseline agent testing harness is prerequisite work that must happen *before* optimizing prompts or switching models**.

```mermaid
flowchart TB
    EvalCase["Eval Case (Scenario + Seeded State)"] --> Sandbox["Isolated Stateful Harness\n(1 Stateful Session + Mock/Staging Tool Backends\nPer Individual Test Case)"]
    Sandbox --> Loop["Multi-Turn Agent Execution\n(Planning + Tool Calls + ADK Workflow / RequestInput)"]
    Loop --> Traj["Captured Full Trajectory & State"]
    Traj --> EvalMetrics["Statistical ML Evaluation\n(multi_turn_task_success +\nmulti_turn_trajectory_quality +\nmulti_turn_tool_use_quality)"]
    Traj --> UnitTools["Deterministic Tool & Schema Checks\n(Isolation + Boundary Assertions)"]
```

---

## 3. Practical Harness Alignment (`agents-cli eval` & ADK 2.0)

In `agents-cli eval` and ADK 2.0 projects, several harness behaviors reflect this exact SDLC + ML intersection:
- **Isolate per-case state cleanly:** Because `eval generate` executes multiple cases concurrently under a shared `eval-cli-user`, keep user-scoped `user:` keys, memories, or mutated files isolated per case (and test deliberate cross-session memory behavior sequentially with `--concurrency 1`).
- **Grade semantic trajectories rather than brittle fixed step lists:** Prefer `multi_turn_tool_use_quality` and `multi_turn_trajectory_quality` so legitimate tool re-orderings under a smarter model don't falsely fail, while pairing deterministic code metrics on critical HITL `RequestInput` / tool-argument boundaries.
- **Avoid production side-effects during bulk harness runs:** Always point agent tool backends at seeded non-prod fixtures or deterministic sandboxes so bulk upgrade sweeps (`N` cases × `K` repeats) cannot corrupt real customer databases.

---

## 4. Applying These Principles From Scratch in Any New Project

To safely prepare an agentic application for repeated Gemini model upgrades:

1. **Build the Stateful Test Harness Before Prompt Optimization:** Stand up reproducible per-case session initialization and safe sandboxed/staging tool backends first so every prompt or model experiment runs repeatably in bulk.
2. **Isolate Environment State Per Test Case:** Reset databases, session scratchpads, and filesystem fixtures cleanly per case so parallel bulk runs never contaminate each other.
3. **Test Tools Both Atomically and Inside Multi-Turn Trajectories:** Pair unit schema/boundary tests on each tool with multi-turn trajectory evaluations (`multi_turn_task_success`, `multi_turn_trajectory_quality`, `multi_turn_tool_use_quality`).
4. **Watch Explicitly for Skipped Validations Under Stronger Models:** Audit candidate traces for bypassed confirmation pauses (`RequestInput`) or skipped pre-checks—not only final text accuracy.
5. **Run Bulk Multi-Case Sweeps Before Cutting Over Traffic:** Require statistical pass rates across representative journeys (and held-back scenarios) under production-like tool latencies before launching shadow or A/B upgrades.
