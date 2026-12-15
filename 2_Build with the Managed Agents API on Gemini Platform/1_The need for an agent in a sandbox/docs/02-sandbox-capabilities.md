# What the Managed Sandbox Provides

## Compute & Execution Environment
- **Persistent filesystem**: Retains files, agent logic, and state across multi-turn interactions.
- **Bash terminal**: Executes shell commands and analysis scripts inside the isolated container.
- **Preloaded toolchain**: Ships with Python 3.11 (`pandas`, `numpy`, `google-genai`), Node 20, and common CLI tools; runtime `pip` / `npm` installs persist.

## Security & Credential Scoping
- **Network isolation**: Closed by default; explicit allowlist required for internet or package access.
- **MCP credential scoping**: Backend auth headers/tokens are sent **only** to their matching configured MCP endpoints.
- **Data scoping (GCS & Skill Registry)**: Attached mounts receive downscoped tokens limited strictly to configured buckets, directories, or skills.

## Connectivity & Governance
- **Extensible integrations**: Supports web APIs and Model Context Protocol (MCP) servers.
- **Project IAM roles**:
  - `aiplatform.user` → run interactions.
  - `aiplatform.admin` → create, update, or delete agents.
