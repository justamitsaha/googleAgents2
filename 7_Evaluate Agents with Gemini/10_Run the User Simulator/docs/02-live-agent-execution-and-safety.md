# Real Agent Execution & Tool Safety Guardrail

A simulated run is only **half-simulated**:
- **Simulated side**: The **User Simulator** generates user messages from the conversation plan.
- **Live side**: The platform executes the **real registered agent version**, so **every tool call actually executes**—producing authentic traces worth scoring.

## No Built-In Tool Sandbox
- Gemini platform provides **no automatic sandbox** blocking tool side effects during User Simulator runs.
- **Required precaution**: Point the evaluated agent version's tools at **eval-safe implementations or non-production backends** before running simulations so generating eval data cannot mutate production systems.
