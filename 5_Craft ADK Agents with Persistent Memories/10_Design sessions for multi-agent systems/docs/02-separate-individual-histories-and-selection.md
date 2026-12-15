# Separate Individual Histories & Selection Guide

## 1. Approach 2: Separate Individual Histories
- **Model**: Each agent maintains its own private session history and behaves as an isolated "black box" to peers and callers.
- **Visibility boundary**: Internal thoughts, intermediate reasoning steps, and tool calls remain confined to the agent's private log.
- **Communication**: Agents exchange only explicit messages containing inputs and final, self-contained outputs.
- **Implementations**:
  - **Agent-as-a-Tool**: Parent agent invokes a specialist agent like a standard function/tool, sending arguments and receiving only the final return value.
  - **Agent-to-Agent (A2A) Protocol**: Autonomous agents communicate across boundaries via structured peer messages while keeping internal sessions private.

## 2. Pattern Comparison
| Dimension | Shared Unified History | Separate Individual Histories |
|---|---|---|
| Log topology | Single central chronological session | One private session per agent |
| Intermediate steps | Visible to all collaborators (can filter/label) | Hidden inside private black-box log |
| Best fit | Tightly coupled handoffs (`sub_agents`, `output_key`) | Decoupled specialists (Agent-as-Tool, A2A) |
