# Agent Definition & Mount Specification

## 1. Background
- **Purpose**: Model permanent agent resource creation on the control plane (`id`, `base_agent`, `system_instruction`, `tools`, `base_environment`), lazy remote container provisioning, GCS/skill mounts, and P4SA bucket permissions.

## 2. Lifecycle & Lazy Provisioning Flow

```mermaid
flowchart TD
    CREATE["agents.create(id, base_agent, system_instruction, base_environment)"] --> LRO["REST LRO (poll done=True & check error)"]
    LRO --> STORED["Agent stored on Control Plane (sandbox NOT provisioned yet)"]
    STORED --> INTERACT["First interaction runs -> Lazy provision remote Linux sandbox"]
    INTERACT --> P4SA{"P4SA has read access on gs://bucket?"}
    P4SA -->|"Yes"| MOUNT["Files appear under /.agent/data as ordinary files"]
    P4SA -->|"No"| ERR["Runtime read fails with 'not found'"]
```

## 3. Pinned Versions
| Component / Config | Version / Value | Notes |
|---|---|---|
| Python | `>=3.11` | Runtime for offline agent registry simulation and SDK usage |
| `base_agent` | `antigravity-preview-05-2026` | Foundation agent used in `configs/cymbal-agent-*.json` |
| Default Mount Path | `/.agent/data` | Standard container mount target for `gcs` data sources |

## 4. Technical Design

### Agent Resource & Environment Schema
- **`AgentResource` (`agent_registry.py`):** Immutable `id`, plus mutable `base_agent`, `description`, `system_instruction`, `tools`, and `base_environment`.
- **`BaseEnvironment`:** `type: "remote"` (lazy container provisioning on first interaction), `sources` (restricted by `VALID_SOURCE_TYPES = {"gcs", "skill"}`), and `network.allowlist` (`{"domain": "*"}` in [`configs/cymbal-agent-dev.json`](../configs/cymbal-agent-dev.json) vs. `{"domain": "inventory.cymbal.internal"}` in [`configs/cymbal-agent-prod.json`](../configs/cymbal-agent-prod.json)).

### Platform & P4SA Contracts (`agent_registry.py`)
1. **`create_rest` / `poll_operation` / `create_sdk`:** REST returns `RestOperation(done=False)` until polled to completion; callers inspect `op.error` even when `done=True`. `create_sdk` polls automatically and raises `RuntimeError` if `op.error` is set.
2. **CRUD & Immutability (`get`, `list`, `update`, `delete`):** `update()` mutates `base_agent`, `description`, `system_instruction`, `tools`, and `base_environment`, raising `ValueError` if `id` is changed.
3. **Lazy Sandbox & P4SA (`start_interaction`, `LazySandbox`, `P4SABucketStore`):** `create_*` leaves `is_sandbox_provisioned() == False`; the first `start_interaction()` provisions `LazySandbox`. Reading a mounted GCS path delegates to `P4SABucketStore.read_as_p4sa()`, which raises `FileNotFoundError("not found: ...")` when P4SA lacks bucket read permission.

## 5. Gherkin Scenarios

```gherkin
Feature: Defining an Agent & Mounting Data

  Scenario: SDK auto-polls create while REST exposes LRO with error checking
    Given a valid agent definition with id "cymbal-merch-analyst"
    When created via REST
    Then an operation handle is returned that must be polled until done
    And callers must verify operation.error is null even when done is true

  Scenario: Agent id is immutable while other fields support CRUD updates
    Given an existing agent "cymbal-merch-analyst"
    When update is called with a new system_instruction
    Then the update succeeds
    And attempting to change id is rejected

  Scenario: Remote sandbox is provisioned lazily on first interaction
    Given an agent defined with base_environment.type = "remote"
    When agents.create finishes
    Then no container is provisioned yet
    And the container provisions only when the first interaction starts

  Scenario: Only gcs and skill source types are permitted
    Given a base_environment with source type "s3"
    When validating the agent definition
    Then validation rejects the unsupported source type

  Scenario: Missing P4SA read access causes runtime 'not found' despite valid create
    Given a gcs mount gs://cymbal-sales to /.agent/data without P4SA read permission
    When the agent is created
    Then creation succeeds
    And reading /.agent/data/q3_sales.csv at runtime fails with "not found"
```
