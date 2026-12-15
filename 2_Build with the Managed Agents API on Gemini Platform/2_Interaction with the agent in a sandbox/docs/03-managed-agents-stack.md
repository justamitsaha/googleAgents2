# Managed Agents API: Responsibility Boundary & Stack

## Clean Boundary
- **You provide (The Intent)**: System instructions (persona & rules), allowed tools, and environment bounds (permitted data & network access).
- **Platform provides (The Runtime)**: Sandbox provisioning/teardown, reason-act loop orchestration, state management, and tool-call dispatch.
- **Outcome**: Complex tasks (e.g., Cymbal Retail) become configuration rather than infrastructure code.

## Capability Stack

| Layer | Owner | Responsibility |
|---|---|---|
| **Composition & configuration** | You (Intent) | System instructions, tool selection, multi-turn behavior |
| **Skills & Skill registry** | Platform (Runtime) | Mounts files and data into the sandbox |
| **Tools (3 kinds)** | Platform (Runtime) | Dispatches built-in, MCP, and local function tools |
| **Managed environment / sandbox** | Platform (Runtime) | Always-on code execution and local filesystem |
