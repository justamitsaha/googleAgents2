# Template Workflow Agents

## Why Multi-Agent Systems
A single `Agent` (`LlmAgent`) degrades when facing:
- **Context window limits**: Huge instructions and tool lists reduce instruction-following reliability.
- **Task specialization**: Distinct domains (billing vs returns) need isolated tools and compliance rules.
- **Parallelism**: Independent checks (inventory, promotions, account standing) waste latency if run sequentially.

## Three Deterministic Template Agents
Execution order/structure is fixed in Python code, not chosen by an LLM:

| Agent | Behavior | When to Use |
|---|---|---|
| `SequentialAgent` | Runs `sub_agents` one after another sharing invocation context/state | Strict step order where step N+1 needs step N's output |
| `ParallelAgent` | Runs `sub_agents` concurrently; write to separate state keys, then synthesize in a following sequential step | Independent checks where latency matters |
| `LoopAgent` | Repeats `sub_agents` until `exit_loop()` is called; always set `max_iterations` ceiling | Iterative draft → critique → refine loops |

## Selection Guide
1. Order matters? → `SequentialAgent` (or ADK 2.0 `Workflow` if branching is needed).
2. Tasks independent? → `ParallelAgent` + sequential gather step.
3. Iterative improvement? → `LoopAgent` with defensive `max_iterations`.
4. Dynamic/non-linear routing? → Coordinator `Agent` with `sub_agents` or ADK 2.0 `Workflow`.
