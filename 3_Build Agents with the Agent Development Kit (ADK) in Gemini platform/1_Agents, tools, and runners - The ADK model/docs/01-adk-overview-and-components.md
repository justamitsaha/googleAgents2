# What ADK Is & Core Components

## Framework Overview
- **ADK (Agent Development Kit)**: Open-source, model-agnostic agent framework (Gemini, Claude, Ollama, LiteLLM). Supports Python (most complete), TypeScript, Go, Java, and Kotlin.
- **Value over raw model APIs**: ADK handles orchestration (context assembly, tool dispatch, retries, state) so your code declares *what* the agent does, not runtime plumbing.
- **Choose ADK for**: Managed tool orchestration (`ToolContext`, MCP, OpenAPI), multi-step workflows, multi-agent collaboration, and production operations (eval, observability, deploy).
- **Course example domain**: Customer support system (billing anomalies, order tracking, returns) using specialist micro-agents under a coordinator.

## Four Core Components
1. **Agents**: Autonomous units of work.
   - `Agent` (`LlmAgent`): uses an LLM as its reasoning engine.
   - Workflow agents (deterministic orchestration without an LLM router): `SequentialAgent`, `ParallelAgent`, `LoopAgent`.
2. **Models**: Language model identifier string configured per agent (mix models by cost/capability).
3. **Tools**: Python functions added to `tools` (ADK derives schema from function name, docstring, and type hints), plus OpenAPI and MCP integrations.
4. **Runner**: Executes the event loop, routes user messages, dispatches tools, and streams results (`adk run` / `adk web` locally; same runner powers Cloud Run / GKE API servers).
