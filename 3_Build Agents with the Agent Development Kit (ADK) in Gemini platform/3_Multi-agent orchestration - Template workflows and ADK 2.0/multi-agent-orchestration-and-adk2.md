# Multi-Agent Orchestration: Template Workflows and ADK 2.0

## Purpose of This Document

As an agent grows to handle billing, shipping, returns, and escalations, stuffing every tool and policy into a single `Agent` degrades accuracy and wastes latency. Yet handing full control to an unconstrained LLM router introduces unpredictable execution paths and context leakage between domains.

**The purpose of this document** is to explain ADK's multi-agent orchestration toolbox—comparing classic **deterministic template workflow agents** (`SequentialAgent`, `ParallelAgent`, `LoopAgent`), **ADK 2.0 graph `Workflow`s** (which unify chains, `Event(route=...)` branching, and `JoinNode` fan-out), and **task-based coordinator collaboration** (`chat`, `task`, and `single_turn` delegation)—and to show how every topology and constraint runs offline in this folder.

### What This Document Covers
1. **Why Multi-Agent Systems**: Context limits, domain specialization, and latency reduction.
2. **Template Workflow Agents vs. ADK 2.0 `Workflow`**: Understanding sequential, parallel, and bounded loop archetypes—and how ADK 2.0 supersedes them.
3. **ADK 2.0 Graph Workflows**: Building explicit directed graphs with `"START"`, `Event(route=...)`, concurrent fan-out, and `JoinNode`.
4. **Task-Based Collaboration (`sub_agents` & `mode`)**: Auto-generated `request_task_<name>` tools, `chat`/`task`/`single_turn` modes, leaf-node rules, and bidirectional context isolation.
5. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`orchestration_engine.py`](orchestration_engine.py), [`support_orchestration_demo.py`](support_orchestration_demo.py), and [`tests/test_orchestration.py`](tests/test_orchestration.py).
6. **Local Verification**: Running the offline test suite and orchestration demo.
7. **Applying These Principles From Scratch in Any New Project**: A decision checklist for structuring multi-agent pipelines cleanly in ADK 2.0.

---

## 1. Why Split Into Multiple Agents?

A single monolithic `Agent` (`LlmAgent`) degrades along three axes:
- **Context window dilution:** Massive instructions and dozens of unrelated tools reduce instruction-following reliability.
- **Task specialization:** Distinct domains (billing compliance vs. returns policy) stay safer with isolated prompts and minimal tool sets.
- **Latency via parallelism:** Independent lookups (inventory, promotions, account standing) waste wall-clock time if forced to execute sequentially.

---

## 2. Template Workflow Agents (and the ADK 2.0 Transition)

In template-based orchestration, execution structure is **fixed in Python code** rather than chosen dynamically by an LLM:

| Template Agent | Execution Behavior | When to Use |
|---|---|---|
| **`SequentialAgent`** | Runs `sub_agents` strictly one after another, sharing invocation context and state. | Step N+1 depends on Step N's output. |
| **`ParallelAgent`** | Runs `sub_agents` concurrently into separate state keys, followed by a sequential gather step. | Independent lookups where latency matters. |
| **`LoopAgent`** | Repeats `sub_agents` until `exit_loop()` is called; **always set `max_iterations`**. | Iterative *draft → critique → refine* loops. |

> **ADK 2.0 Note:** Starting in `google-adk >= 2.0.0`, the graph **`Workflow`** API replaces the legacy `SequentialAgent`, `ParallelAgent`, and `LoopAgent` classes with one composable directed graph (handling chains, fan-out/fan-in, routed loops, per-node retries, and `RequestInput` HITL pauses). Understanding the three template patterns remains essential because every `Workflow` composes those exact shapes.

---

## 3. ADK 2.0 Graph Workflows (`Workflow`, `Event`, `JoinNode`)

```mermaid
flowchart LR
    START(["START"]) --> CLF["classifier"] --> RTR["router"]
    RTR -->|"Plain value (Fan-out)"| B["billing_agent"]
    RTR -->|"Plain value (Fan-out)"| S["shipping_agent"]
    RTR -->|"Plain value (Fan-out)"| R["returns_agent"]
    B --> J["JoinNode"]
    S --> J
    R --> J
    J --> SYN["synthesizer"]
```

`Workflow(name=..., edges=[...])` models execution as an explicit directed graph mixing LLM `Agent` nodes, deterministic Python functions, tools, and nested `Workflow` objects:
- **Entry & chains:** `"START"` marks the entry point; tuples like `("START", a, b, c)` express sequential pipelines.
- **Typed payloads & instructions:** Return values wrap into `Event` objects; Pydantic hints validate inputs, and `{ClassName.property}` (or state keys) populate downstream instructions. *(Keep large payloads in artifacts, not events.)*
- **Conditional routing (`Event(route=...)`):** A router node returns `Event(route="BILLING")`, and a dictionary edge maps each route string to its target node:
  ```python
  root_agent = Workflow(
      name="support_workflow",
      edges=[
          ("START", classifier, router),
          (router, {"BILLING": billing_agent, "SHIPPING": shipping_agent, "RETURNS": returns_agent}),
      ],
  )
  ```
- **Parallel fan-out & `JoinNode`:** When a node returns a plain value (without `Event(route=...)`), multiple outgoing edges execute **concurrently**. **`JoinNode`** waits for all incoming branch results and passes the combined dictionary downstream to `synthesizer`.

---

## 4. Dynamic Task-Based Collaboration (`sub_agents` & `mode`)

When routing cannot be expressed as a static graph edge, pass `sub_agents=[...]` to a coordinator `Agent`. ADK auto-generates `request_task_<agent_name>` tools so the coordinator LLM can delegate dynamically.

### Three Delegation Modes (`mode` on Sub-Agent)

| Mode | User Interaction | Output Shape | Execution | Use When |
|---|---|---|---|---|
| **`chat`** *(default)* | Full conversation transfer; explicit transfer back | Unstructured | Single active | Open-ended specialist dialogue |
| **`task`** | Specialist may ask the user clarifying questions | Structured (`output_schema`) | **Sequential** | Scoped task needing user clarification |
| **`single_turn`** | None (autonomous) | Structured (`output_schema`) | **Parallelizable** | Independent queries (e.g., billing + shipping in one turn) |

### Three Mandatory Constraints
1. **Leaf-node rule:** `task` and `single_turn` sub-agents **cannot** have their own `sub_agents` (preventing unbounded delegation trees).
2. **Branch audit trail:** Each delegation records a dedicated session branch for observability.
3. **Bidirectional context isolation:** The specialist sees *only* what the coordinator passes in the delegated task (not the entire chat history), and the coordinator sees *only* the tool call and structured response (never the specialist's internal reasoning).

---

## 5. End-to-End Walkthrough of the Reference Implementation

This lesson folder simulates all three orchestration models in pure Python:

1. **Orchestration Engine ([`orchestration_engine.py`](orchestration_engine.py)):**
   - Implements `SequentialAgent`, concurrent `ParallelAgent` (via `ThreadPoolExecutor`), and bounded `LoopAgent` (`exit_loop()` + `max_iterations >= 1`).
   - Implements ADK 2.0 `Workflow`, `Event`, and `JoinNode`: supports `"START"` chains, conditional `Event(route=...)` dictionaries, and unlabelled multi-edge parallel fan-out merging at `JoinNode`.
   - Implements `SimpleAgent` (enforcing the leaf-node rule with `ValueError` for `task`/`single_turn` with nested `sub_agents`) and `CoordinatorRunner` (auto-generating `request_task_<name>`, running multiple `single_turn` delegations in parallel, recording `SessionBranch` audit logs, and hiding specialist `internal_reasoning`).
2. **Customer Support Demo ([`support_orchestration_demo.py`](support_orchestration_demo.py)):**
   - Runs a `LoopAgent` with `max_iterations=5` that exits early at attempt 2 via `exit_loop()`.
   - Executes an ADK 2.0 `Workflow` fan-out across `billing_agent`, `shipping_agent`, and `returns_agent` converging at `JoinNode` → `synthesizer`.
   - Runs `CoordinatorRunner` with parallel `single_turn` billing and shipping specialists.
3. **1-to-1 Gherkin Verification ([`tests/test_orchestration.py`](tests/test_orchestration.py) & [`specs/multi-agent-orchestration.md`](specs/multi-agent-orchestration.md)):**
   - Verifies template execution (`SequentialAgent`, `ParallelAgent`, bounded + early-exit `LoopAgent`), `Event(route=...)` conditional skips, concurrent fan-out + `JoinNode`, parallel `single_turn` isolation vs. sequential `task` clarification, and the leaf-node `ValueError`.

---

## 6. Local Verification

From this lesson directory, run the offline unit tests and orchestration demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the customer-support orchestration demo:** `python support_orchestration_demo.py`

---

## 7. Applying These Principles From Scratch in Any New Project

When architecting a multi-agent system in ADK 2.0 from scratch:

1. **Prefer ADK 2.0 `Workflow` for deterministic topologies:** Model pipelines, conditional routing (`Event(route=...)`), parallel fan-out + `JoinNode`, and bounded loops directly as a `Workflow` graph rather than legacy `SequentialAgent`/`ParallelAgent` wrappers.
2. **Reserve `sub_agents` + `CoordinatorRunner` for dynamic routing:** Use `mode="single_turn"` with `output_schema` whenever specialists are independent so the coordinator can invoke them in parallel without user-turn blocking.
3. **Enforce leaf-node boundaries & context isolation:** Keep `task`/`single_turn` specialists flat (no nested `sub_agents`) and pass only the minimal task payload needed—never the raw full conversation transcript.
4. **Bound every loop and keep payloads small:** Always set an explicit iteration ceiling on loops and store large documents in artifacts rather than event payloads.
5. **Unit-test every branch and merge offline:** Verify conditional routes, `JoinNode` keys, loop termination, and `ValueError` structural guards in `unittest` before attaching live LLM models.
