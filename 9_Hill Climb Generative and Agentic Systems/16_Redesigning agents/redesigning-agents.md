# Redesigning Agents

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Implementing redesign`)
> **Lesson:** 16 — Redesigning agents

## Purpose of This Document

Prompt wording and tool docstrings can only take a system so far when the **shape of the agent itself**—which model calls happen, in what order, with what context, and under which routing conditions—causes hallucinations, context overflow, loops, or excessive latency. This guide explains how to look past framework vocabulary to redesign the actual execution graph of model calls: knowing when to **split steps apart or fuse them together**, how to apply four recurring structural patterns (**Parallelization**, **Explicit loop boundaries**, **Supervisor-worker**, **Verification**), and how those patterns map cleanly onto **ADK 2.0 `Workflow` graphs**.

---

## What This Document Covers

1. **Agent Design vs. Prompt Tuning:** Seeing frameworks as call-graph orchestrators and understanding how execution order shapes quality, cost, and latency.
2. **Sequential Redesign (`Step decomposition` vs. `Step fusing`):** Trading per-step reasoning reliability against latency/token overhead, and knowing when rigid pipelines hurt adaptability.
3. **Four Structural Redesign Patterns:** Matching **Parallelization**, **Explicit loop boundaries**, **Supervisor-worker**, and **Verification** directly to diagnosed failure modes.
4. **Bridging to ADK 2.0 `Workflow` & `agents-cli`:** Implementing graph decomposition, fan-out/fan-in (`JoinNode`), route-controlled retries, and isolated verification nodes cleanly.
5. **Applying These Principles From Scratch in Any New Project:** Practical principles for designing lean, bounded, offline-testable workflow topologies from day one.

---

## 1. Agent Redesign vs. Prompt Tuning

Beneath every framework abstraction, an agent is fundamentally **a sequence of model calls executed in a specific order under specific conditions**. That execution structure directly controls quality, cost, and latency.

For instance, asking a single prompt to compare five oversized documents at once hits context-window crowding and lost-in-the-middle errors. Redesigning the call structure to **summarize each document sequentially in isolation and then compare the compact summaries** solves a failure that no amount of prompt wording polish could fix.

### Seeing Through Framework Abstractions
Frameworks eliminate boilerplate for context tracking, prompt chaining, and tool wiring, so you should use them—but **never blindly**. Before modifying an agent during hill climbing, understand *how* changing your framework specification actually alters the runtime order and prompt payload of downstream model calls. Otherwise, you are redesigning blind.

---

## 2. Sequential Redesign: Step Decomposition vs. Step Fusing

Along a linear trajectory, a **step** (often recorded as an observability **span**) represents one discrete execution unit. The foundational sequential redesign levers move in opposite directions:

| Sequential Lever | How It Works | Strengths | Trade-Offs & When to Avoid |
| :--- | :--- | :--- | :--- |
| **Step decomposition** | Splits one complex step into dedicated sequential model calls (e.g., `parse -> retrieve -> plan -> draft -> verify`). | Cuts reasoning load per call, reducing hallucinations and step errors; isolates unreliable early sub-tasks. | Adds extra turns, token cost, and end-to-end latency. **Avoid rigid fixed sequences** when the agent must adapt its plan dynamically based on intermediate discoveries. |
| **Step fusing** | Combines multiple operations into one model call (e.g., merging extraction, verification, format validation, and XML conversion). | Slashes round-trip latency and repeated prompt token overhead. | Increases cognitive load on a single model turn, risking accuracy drops on harder inputs. |

**Rule of thumb:** Start lean, **decompose** specifically when trajectory RCA isolates an overburdened sub-task failing inside a combined turn, and **fuse** predictable boilerplate steps once quality headroom is safe and cost/latency becomes the primary target.

---

## 3. Structural Redesign Patterns

Once a purely linear chain limits improvement, moving to **graph-based or hierarchical agent architectures** unlocks four structural patterns—each addressing a distinct trajectory failure class:

| Structural Pattern | Failure Mode It Addresses | Mechanism |
| :--- | :--- | :--- |
| **Parallelization** | High latency | Executes independent subtasks concurrently across parallel subagents or branches, merging results afterward. |
| **Explicit loop boundaries** | Loops and stagnation | Adds explicit loop counters, tracked progress state, and deterministic error fallbacks so agents never spin indefinitely. |
| **Supervisor-worker** | Context bloat and tool selection errors | Replaces a monolithic tool-heavy agent with an orchestrator delegating to focused specialist subagents carrying small tool subsets. |
| **Verification** | Output quality issues | Inserts a critic/autorater model check or deterministic validator before returning output (or at every turn inside a loop). |

### Combining Patterns in Production
Robust workflows frequently compose **supervisor-worker delegation**, **parallelization**, and **verification** inside one bounded feedback loop:

```mermaid
flowchart TD
    In["User Request"] --> Orch["1. Orchestrate & Delegate\n(Supervisor breaks down main task)"]
    Orch -->|"Independent Branch A"| WA["2a. Worker Subagent A\n(Focused tools + isolated context)"]
    Orch -->|"Independent Branch B"| WB["2b. Worker Subagent B\n(Focused tools + isolated context)"]
    WA --> Ver["3. Verify Results\n(Critic / Autorater / Deterministic Check)"]
    WB --> Ver
    Ver -->|"Pass (Meets Rubric & Loop Budget)"| Out["Return Validated Output"]
    Ver -->|"Fail (Under Loop Limit)"| Orch
```

1. **Orchestrate and delegate:** The supervisor splits the user goal into independent workstreams.
2. **Execute subtasks concurrently:** Worker subagents run in parallel with scoped context and minimal tools, sending results downstream.
3. **Verify results:** A dedicated verifier (deterministic check and/or calibrated rubric critic) inspects the combined result.
4. **Pass or bounded retry:** Passing criteria emit the final output; failures route back to the orchestrator with diagnostic feedback while honoring an explicit retry ceiling.

---

## 4. Bridging Agent Redesign to ADK 2.0 `Workflow` & `agents-cli`

In **ADK 2.0 (`google-adk >= 2.0.0`)**, explicit graph **`Workflow`** orchestration replaces legacy `SequentialAgent`, `ParallelAgent`, and `LoopAgent` chains, giving you direct control over every redesign pattern in this lesson (`google-agents-cli-adk-code/references/adk-python-workflows.md`):

- **Decomposition & clean step isolation (`LlmAgent` nodes):** By default, `LlmAgent` nodes inside a `Workflow` execute `single_turn` with `include_contents="none"`, seeing only the explicit predecessor `node_input` rather than carrying full conversation bloat—making step decomposition and supervisor-worker isolation clean by default.
- **Parallelization (`edges` fan-out + `JoinNode` + `max_concurrency`):** Fan out from an orchestrator or `START` to parallel worker branches and synchronize them at a `JoinNode` (receiving a `dict` keyed by predecessor node name) with `max_concurrency` limits.
- **Explicit loop boundaries & verification routing:** Deterministic `FunctionNode` checkpoints inspect `ctx.state` counters, enforce `RetryConfig` / `timeout`, and emit `Event(output=..., route=...)` so failed verification edges loop only up to a deterministic cap before falling back via `'__DEFAULT__'`.
- **Evaluating structural edits in `agents-cli`:** Because changing graph topology alters both accuracy and multi-turn latency, keep prompts/models constant during a structural refactor, compare `train` and `holdout` against baseline noise (`google-agents-cli-eval/references/hillclimb.md`), and verify latency/token savings across **3 fixed warm runs**.

---

## 5. Applying These Principles From Scratch in Any New Project

Adopt these architectural guardrails when designing a new agent system from scratch:

1. **Specify Stage Boundaries & Exit Criteria First (SDD & Gherkin):**
   - Document multi-step behavior as `Given / When / Then` specs defining valid transitions, parallel dependencies, and maximum retry budgets before coding prompts or graph edges.
2. **Default to Simple Topologies—Decompose Only on Trajectory Evidence:**
   - Avoid premature multi-agent sprawl. Begin with minimal steps, instrument spans cleanly, and split into `Workflow` branches or supervisor-worker nodes only where trajectory RCA proves single-turn overload, latency bottlenecks, or tool confusion.
3. **Hard-Code Loop Limits & Fallbacks Outside Prompts:**
   - Never rely solely on natural-language instructions ("try at most twice") to stop runaway loops. Enforce iteration caps, `timeout` settings, and `'__DEFAULT__'` fallback routes deterministically in workflow/code state.
4. **Verify Graph Routing, State Transitions & Fused Schemas Offline:**
   - Test `FunctionNode` routing branches, loop-counter termination, `JoinNode` aggregation, and deterministic verification rules offline via `unittest` mocks with zero LLM calls before running live `train` and `holdout` evals.
