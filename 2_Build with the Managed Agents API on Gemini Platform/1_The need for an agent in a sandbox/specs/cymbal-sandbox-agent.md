# Cymbal Retail Sandbox Agent Specification

## 1. Background
- **Hero Task**: Diagnose why Northeast umbrella sales dropped 18% in Q3 by pulling Q3 sales data, ranking the 5 worst-declining products, checking live inventory, and classifying whether the root cause is a **demand problem** or a **stock problem**.
- **Infrastructure-First Principle**: Define the security boundary (zero ambient credentials, default-deny egress, downscoped storage mounts, endpoint-scoped MCP tokens, IAM separation) *before* executing agent analysis logic.

## 2. Security Boundary Architecture

```mermaid
flowchart LR
    CALLER["Caller (IAM: aiplatform.user / admin)"] --> SBX["Managed Sandbox (Zero Ambient Creds, 7-day TTL, env_id)"]
    SBX -->|"Downscoped SA Read"| GCS["GCS Mount: cymbal-retail-analytics/sales/q3/northeast/"]
    SBX -->|"Network Allowlist + Scoped MCP Token"| MCP["MCP Endpoint: https://inventory.cymbal.internal/mcp"]
    SBX -.->|"Blocked (Default Deny)"| EXT["Undeclared External URLs / Other Buckets"]
```

## 3. Pinned Versions
| Component / Runtime | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Preloaded inside managed sandbox (`pandas`, `numpy`, `google-genai`) |
| Node.js | `20` | Preloaded inside managed sandbox for JS/CLI tooling |
| Sandbox Runtime | `linux-managed-sandbox` | Antigravity harness, `7`-day rolling TTL, zero ambient creds |

## 4. Technical Design

### Declarative Policy (`configs/sandbox-policy.json`)
- **`sandbox`:** `ttl_days = 7`, `ambient_credentials = false`, preloaded Python 3.11 + Node 20 + bash toolchain.
- **`iam`:** `interact_role = "roles/aiplatform.user"`, `manage_agent_role = "roles/aiplatform.admin"`.
- **`network`:** `default_egress = "deny"`, explicit `allowlist` (`["https://inventory.cymbal.internal/mcp"]`).
- **`mcp_servers`:** Endpoint-to-secret mappings (`auth_header` + `scoped_token_ref`) so tokens are only attached to their matching URL.
- **`mounts`:** Downscoped read-only `gcs` and `skill_registry` mounts restricted by `allowed_prefixes`.

### Module Contracts (`sandbox_boundary.py` & `cymbal_analyzer.py`)
1. **`authorize_iam(policy, caller_role, action)`:** Allows `interact_role` or `manage_agent_role` for `"interact"`, and requires `manage_agent_role` for `"create"`, `"update"`, or `"delete"`.
2. **`EgressGuard.request(url, transport)`:** Blocks non-allowlisted URLs when `default_egress == "deny"` and attaches a scoped `Bearer` header only for matching MCP endpoints.
3. **`MountScopeGuard.read(bucket, object_path, reader)`:** Permits reads only if `bucket` is mounted and `object_path` starts with one of its `allowed_prefixes`.
4. **`SandboxEnvironment` / `SandboxPool`:** Rejects policies with `ambient_credentials=True`, resets `expires_at` (`+7` days) on every interaction (`touch()`), and shares files across agents using the same `env_id`.
5. **`run_cymbal_umbrella_diagnosis(...)` & `classify_decline_root_cause(...)`:** Pulls Q3 sales from the downscoped GCS mount, sorts the 5 worst-declining SKUs by `change_pct`, queries live inventory via the allowlisted MCP endpoint, classifies `STOCK_PROBLEM` vs `DEMAND_PROBLEM` vs `MIXED_PROBLEM`, and persists `output/diagnosis.json` inside the sandbox.

## 5. Gherkin Scenarios

```gherkin
Feature: Managed Sandbox Security & Cymbal Retail Hero Task

  Scenario: Sandbox has no ambient credentials and denies undeclared egress
    Given a managed sandbox with network default_egress set to deny
    When the agent attempts an outbound request to an undeclared URL
    Then the egress guard blocks the request and never leaks MCP tokens

  Scenario: MCP token is attached only to the matching endpoint
    Given an MCP server configured at https://inventory.cymbal.internal/mcp
    When the agent calls https://inventory.cymbal.internal/mcp
    Then the request is permitted and receives only that endpoint's scoped auth header

  Scenario: Downscoped GCS mount restricts reads to allowed prefixes
    Given a GCS mount scoped to cymbal-retail-analytics/sales/q3/northeast/
    When the agent reads sales/q3/northeast/q3_umbrella_sales.json
    Then the read succeeds
    And reading finance/payroll.csv from the same or another bucket is denied

  Scenario: IAM roles separate interaction from agent lifecycle management
    Given a caller with roles/aiplatform.user
    When the caller runs an interaction
    Then it succeeds
    And creating or deleting an agent requires roles/aiplatform.admin

  Scenario: Multi-agent collaboration shares env_id and resets 7-day TTL
    Given Agent A writes analysis artifacts into env_id "cymbal-q3-env"
    When Agent B connects with env_id "cymbal-q3-env"
    Then Agent B can read Agent A's persisted files and the 7-day TTL resets

  Scenario: Cymbal Retail umbrella decline diagnosis
    Given Q3 Northeast umbrella sales and live inventory data
    When the agent finds the 5 worst-declining products and checks their live stock
    Then it identifies the 5 worst-declining SKUs and classifies demand vs stock problem
```
