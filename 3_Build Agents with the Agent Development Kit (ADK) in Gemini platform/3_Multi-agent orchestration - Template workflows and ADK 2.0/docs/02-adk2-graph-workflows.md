# ADK 2.0 Graph Workflows

## `Workflow` Class & Nodes
`Workflow(name=..., edges=[...])` models execution as an explicit directed graph mixing LLM `Agent` nodes, deterministic Python functions, tools, and nested `Workflow` objects.
- `"START"` marks the entry point; tuples like `("START", a, b, c)` form sequential chains.
- Return values are wrapped in `Event`; Pydantic hints validate inputs and `{ClassName.property}` substitutes upstream output fields into downstream agent instructions. (Keep large payloads in artifacts, not events.)

## Conditional Routing (`Event(route=...)`)
A router function returns `Event(route="BILLING")`, and an `edges` dictionary maps each route string to its target node:

```python
root_agent = Workflow(
    name="support_workflow",
    edges=[
        ("START", classifier, router),
        (router, {"BILLING": billing_agent, "SHIPPING": shipping_agent, "RETURNS": returns_agent}),
    ],
)
```

## Parallel Fan-Out & `JoinNode`
- When a node returns a plain value (no `Event(route=...)`), multiple outgoing edges from that node execute **concurrently** as fan-out.
- **`JoinNode`** collects all incoming branch outputs and passes them together to the downstream synthesizer.

```python
edges = [
    ("START", classifier, router),
    (router, billing_agent), (router, shipping_agent), (router, returns_agent),
    (billing_agent, join), (shipping_agent, join), (returns_agent, join),
    (join, synthesizer),
]
```
