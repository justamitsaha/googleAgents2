# Tools, Skills & Subagents in Evaluation

End-to-end evaluation shows **whether** an agent failed; evaluating internal components during **hill climbing** shows **why** it failed and quantifies each component's latency and cost.

## 1. Component Definitions
- **Tool**: Programmatic function enforcing fixed input and output rules *(e.g., DB API taking `customer_id` and returning active `order_ids`)*.
- **Skill**: Functional capability guiding model reasoning and optionally invoking tools *(e.g., `customer_order_retrieval` instructing search -> status check -> summary)*.
- **Subagent**: Specialized agent delegated control by a parent agent to complete a bounded subtask.

## 2. Diagnostic Role During Hill Climbing
- Isolate bugs *(e.g., wrong refund amount)* to the responsible layer before editing prompts blindly.
- Measure per-tool, per-skill, and per-subagent latency/cost overhead to guide optimization tradeoffs.
