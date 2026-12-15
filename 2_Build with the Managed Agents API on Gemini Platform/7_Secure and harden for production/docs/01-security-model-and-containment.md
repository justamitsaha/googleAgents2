# Security Model & Data Containment

## Core Principle
Personal credentials never enter the sandbox where the agent executes code.

## Three Enforcement Layers
1. **IAM**: `aiplatform.user` runs interactions; `aiplatform.admin` creates, updates, or deletes agents.
2. **Platform service account (P4SA)**: Per-project identity reads mounted data/skills using downscoped tokens limited to each specific source.
3. **Isolated sandbox**: Code execution container with no standing project access.

## Four Containment Guarantees
- **No standing project access**: Code cannot reach unmounted buckets, repositories, or files.
- **Per-source tokens**: Mounting one bucket grants zero access to any other bucket.
- **Empty default allowlist**: Outbound network traffic is blocked until domains are explicitly approved.
- **Endpoint-bound MCP auth**: MCP headers travel only to their declared endpoint URL.
