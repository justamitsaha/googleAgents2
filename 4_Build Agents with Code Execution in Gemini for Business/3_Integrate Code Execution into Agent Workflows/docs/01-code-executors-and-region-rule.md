# Integration Paths & Choosing a Code Executor

## Direct SDK vs ADK Orchestration
- **Direct Gemini SDK calls**: Your code controls the loop, calls `execute_code`, and passes results onward (best for custom orchestration or non-ADK frameworks).
- **ADK Orchestration**: Delegates the generate → `execute_code` → interpret → answer cycle to an `LlmAgent` configured with a `code_executor`.

## Two ADK Code Executors

| Executor | Execution Environment | State Across Turns | Region Constraint | Best For |
|---|---|---|---|---|
| `AgentEngineSandboxCodeExecutor` | Managed isolated sandbox (`projects/.../codeSessions/...`) | **Yes** (persistent across turns) | **Requires `us-central1`** (other regions error at runtime) | Production enterprise workloads on real data |
| `BuiltInCodeExecutor` | In-process with the agent (no sandbox) | **No** (stateless per call) | None | Local prototyping / low-risk tasks without isolation |

## Five-Stage Execution Flow (`AgentEngineSandboxCodeExecutor`)
1. Analyst prompts `LlmAgent`.
2. `LlmAgent` generates Python and passes it to `AgentEngineSandboxCodeExecutor`.
3. Executor calls `execute_code()` inside the isolated `us-central1` sandbox.
4. Sandbox streams chunked bytes (`stdout`, `stderr`, generated files).
5. Executor parses chunks back into context; `LlmAgent` returns the final answer.
