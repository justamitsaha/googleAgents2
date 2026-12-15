# Session History vs Context & Shared Unified History

## 1. Session History vs LLM Context
- **Session history**: Permanent, unabridged chronological transcript of every user message, agent response, tool call, and observation across the interaction.
- **Context**: Tailored payload passed to the LLM for a single turn—built from relevant excerpts of history plus formatting or guiding preambles.
- Session architecture decides **what history is shared across agents**, independent of how each agent formats its own LLM prompt context.

## 2. Approach 1: Shared Unified History
- **Model**: All participating agents read from and append every message, tool call, and observation to one central session log in chronological order.
- **Best for**: Tightly coupled, multi-step collaborative workflows requiring a single source of truth where one agent's output directly feeds the next.
- **Context processing**: Sub-agents may filter the shared log for relevant events or prefix speaker labels (`[researcher]`) before calling an LLM.
- **ADK delegation (`LlmAgent`)**: Passing `sub_agents=[...]` runs LLM-driven delegation inside the **root session**—intermediary sub-agent events write to that shared session, and `output_key="..."` optionally saves a sub-agent's final output into shared session `state`.
  ```python
  from google.adk.agents import LlmAgent

  sub_agent_1 = LlmAgent(...)
  sub_agent_2 = LlmAgent(..., output_key="draft_summary")
  root_agent = LlmAgent(..., sub_agents=[sub_agent_1, sub_agent_2])
  ```
