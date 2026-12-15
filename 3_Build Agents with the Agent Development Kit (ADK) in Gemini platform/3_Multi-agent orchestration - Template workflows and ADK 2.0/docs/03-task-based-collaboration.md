# Task-Based Collaboration

Passing `sub_agents=[...]` to a coordinator `Agent` auto-generates `request_task_<agent_name>` tools so the coordinator model can delegate dynamically.

## Three Delegation Modes (`mode` on sub-agent)

| Mode | User Interaction | Output | Execution | Use When |
|---|---|---|---|---|
| `chat` (default) | Full conversation transfer; explicit transfer back | Unstructured | Single active | Open-ended specialist dialogue |
| `task` | Specialist can ask user clarifying questions | Structured (`output_schema`) | **Sequential** | Scoped task needing user clarification |
| `single_turn` | None (autonomous) | Structured (`output_schema`) | **Parallelizable** | Independent queries (e.g., billing + shipping in same turn) |

## Three Mandatory Constraints
1. **Leaf-node rule**: `task` and `single_turn` sub-agents cannot have their own `sub_agents`.
2. **Branch audit trail**: Each delegation is recorded as a dedicated session branch.
3. **Bidirectional context isolation**: Specialist sees only what the coordinator passes; coordinator sees only the tool call + structured response (not the specialist's internal reasoning).
