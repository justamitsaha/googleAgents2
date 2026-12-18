# Multi-Agent Orchestration Specification

## 1. Background
- **Purpose**: Model both ADK orchestration toolsets in customer support: deterministic template agents (`SequentialAgent`, `ParallelAgent`, `LoopAgent`), ADK 2.0 `Workflow` graphs (sequential chains, `Event(route=...)` conditional routing, unlabelled parallel fan-out + `JoinNode`), and task-based collaboration (`sub_agents` generating `request_task_<name>`, `chat`/`task`/`single_turn` modes, leaf-node rule, and bidirectional context isolation).

## 2. Orchestration Topologies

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

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Required by ADK 2.0 `Workflow` API and `ThreadPoolExecutor` concurrency |
| `google-adk` (ADK 2.0) | `>=2.0.0` (`2.16.0`) | Graph `Workflow`, `Event`, `JoinNode` (modeled offline in `orchestration_engine.py`) |
| Delegation Modes | `chat`, `task`, `single_turn` | Task-based `sub_agents` generating `request_task_<name>` |

## 4. Technical Design

### Orchestration Primitives (`orchestration_engine.py`)
1. **Template Workflow Agents:**
   - `SequentialAgent`: runs `sub_agents` in strict order sharing `state`.
   - `ParallelAgent`: executes `sub_agents` concurrently via `ThreadPoolExecutor`, storing each result under its `output_key`.
   - `LoopAgent`: repeats `sub_agents` until `exit_loop()` raises `ExitLoopSignal` or `max_iterations` is reached (`>= 1`).
2. **ADK 2.0 Graph `Workflow`:**
   - `Workflow(name, edges)` supports `"START"` chains, conditional routing via `Event(payload=..., route=...)` + dict edge mappings, and unlabelled multi-edge concurrent fan-out converging at `JoinNode(name)` (passing `{branch_name: output}` downstream).
3. **Task-Based Collaboration (`CoordinatorRunner` & `SimpleAgent`):**
   - `SimpleAgent` enforces the leaf-node constraint (`ValueError` if `mode in ("task", "single_turn")` has non-empty `sub_agents`).
   - `CoordinatorRunner` generates `request_task_<name>` tools, runs multiple `single_turn` calls concurrently (while `task` calls run sequentially with clarification support), records `SessionBranch` audit trails, and isolates internal specialist reasoning from the coordinator.

## 5. Gherkin Scenarios

```gherkin
Feature: Template Workflows, ADK 2.0 Graph Workflows, and Task-Based Collaboration

  Scenario: Template workflow agents enforce sequential, parallel, and bounded loop execution
    Given SequentialAgent, ParallelAgent, and LoopAgent with max_iterations=5
    When each executes its sub-agents
    Then SequentialAgent preserves order and shared state
    And ParallelAgent runs sub-agents concurrently into separate keys
    And LoopAgent stops immediately on exit_loop() or caps at max_iterations

  Scenario: ADK 2.0 Workflow routes conditionally using Event(route=...)
    Given a Workflow with router returning Event(route="BILLING")
    When the workflow executes
    Then only billing_agent runs and shipping_agent / returns_agent are skipped

  Scenario: ADK 2.0 Workflow fans out in parallel and merges at JoinNode
    Given a Workflow where router returns a plain value feeding three outgoing edges into JoinNode
    When the workflow executes
    Then billing_agent, shipping_agent, and returns_agent run concurrently
    And JoinNode passes all three outputs together to synthesizer

  Scenario: Task-based collaboration runs single_turn specialists in parallel with isolated context
    Given support_coordinator with billing_agent(mode="single_turn") and shipping_agent(mode="single_turn")
    When the coordinator invokes request_task_billing_agent and request_task_shipping_agent in one turn
    Then both run concurrently without user interaction
    And each delegation writes an isolated session branch hiding internal reasoning from the coordinator

  Scenario: Task and single_turn sub-agents reject nested sub_agents
    Given an Agent configured with mode="task" or mode="single_turn"
    When sub_agents is non-empty
    Then validation raises a ValueError enforcing the leaf-node constraint
```
