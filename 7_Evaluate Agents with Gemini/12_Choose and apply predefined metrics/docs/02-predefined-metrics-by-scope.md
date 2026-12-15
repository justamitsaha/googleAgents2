# Predefined Metrics by Scope & Experiment Defaults

Match metric scope to failure behavior—**compounding multi-turn errors slip past single-turn metrics**:

| Scope | Predefined Metric | What It Grades |
|---|---|---|
| Single-turn | **Agent Final Response Quality** *(Default)* | Quality of one final response |
| Single-turn | **Agent Hallucination** *(Default)* | Whether one response is grounded |
| Single-turn | **Agent Tool Use Quality** *(Default)* | Correctness of a tool call in one turn |
| Single-turn | **Safety** *(Default)* | Safety of one response |
| Multi-turn | **Agent Multi-Turn Task Success** | Whether the full conversation reached its goal |
| Multi-turn | **Agent Multi-Turn Tool Use Quality** | Tool usage coherence across all turns |
| Multi-turn | **Agent Multi-Turn Trajectory Quality** | Overall path efficiency across turns |

- **New Experiment defaults**: Automatically pre-selects the 4 single-turn metrics (*Response Quality, Hallucination, Tool Use Quality, Safety*); add multi-turn metrics or remove defaults to match evaluation goals.
