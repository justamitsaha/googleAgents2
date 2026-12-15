# Security Boundary & Sandbox Lifecycle

## Security Boundary Model

| Component / Boundary | Security Role |
|---|---|
| **Project IAM** | Controls who is permitted to call the service (`aiplatform.user` / `aiplatform.admin`) |
| **Platform service account** | Authorized identity that reads data on your behalf |
| **Managed sandbox** | Isolated execution & filesystem with **no ambient credentials** |
| **Network allowlist** | Closed by default; governs all outbound (egress) traffic |
| **External systems egress** | Permits outbound calls only to declared URLs with endpoint-specific tokens |
| **Bucket & skills egress** | Grants read access to mounted buckets/skills via authorized service-account tokens |

## Lifecycle & Collaboration Rules
- **Orchestration**: Managed sandbox uses the Antigravity harness.
- **Sandbox TTL**: **7 days**; every new interaction resets the TTL timer.
- **Config persistence**: Agent configurations persist until an explicit `DELETE` to the Agents API.
- **Multi-agent sharing**: Multiple agents share the same sandbox filesystem and state when given the same `env_id`.
