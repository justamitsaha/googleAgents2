# Control Plane vs Data Plane

## Control Plane (`Agents API`)
- **Purpose**: Create, read, update, and delete reusable agent configurations.
- **What it stores**: Agent persona (`system_instruction`), allowed tools, and environment bounds; persists until explicitly deleted.
- **LRO pattern**: `client.agents.create(...)` returns a **Long-Running Operation (LRO)** handle, not the final agent. Poll the handle until `done`, then read the agent.

```python
# Control plane: define the agent once.
op = client.agents.create(id="cymbal-merch-analyst", base_agent=..., system_instruction=...)
```

## Data Plane (`Interactions API`)
- **Purpose**: Execute an agent at runtime for a single conversation/run.
- **How it works**: Fetches the stored agent configuration, hands it to the harness + runtime (tools, skills, filesystem), runs the reason-act loop, and returns the final response.
- **Lifecycle**: Ephemeral per run — define once on the control plane, run many times on the data plane.

```python
# Data plane: run it as often as you like.
client.interactions.create(agent="cymbal-merch-analyst", input="Umbrella sales dropped 18%...")
```
