# Component Root-Cause Isolation Strategy

Evaluate each layer with the check suited to its abstraction level:

- **Subagent evaluation**: Verify parent delegated to the right specialized subagent with accurate subtask framing and clean handoff output.
- **Skill evaluation**: Verify model followed the skill's multi-step reasoning workflow *(e.g., lookup -> verify eligibility -> summarize)* and satisfied outcome criteria.
- **Tool evaluation**: Apply deterministic schema/input/output assertions to confirm exact contract compliance, zero runtime errors, and bounded latency/cost.
