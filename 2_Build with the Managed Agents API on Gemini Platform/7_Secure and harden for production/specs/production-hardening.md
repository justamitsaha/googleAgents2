# Production Hardening & Operations Specification

## 1. Background
- **Purpose**: Enforce strict data containment (no standing project access, per-source tokens), model REST-only `PATCH ?update_mask=base_environment` hardening (including the current-release `INVALID_ARGUMENT` constraint on specific domains), respect platform limits, and record explainability/cost audit logs.

## 2. Hardening & Audit Flow

```mermaid
flowchart TD
    DEV["Dev Agent (allowlist: '*')"] --> PATCH["REST PATCH ?update_mask=base_environment (Resend existing sources + new allowlist)"]
    PATCH --> CHECK{"Current release supports domain-level allowlist?"}
    CHECK -->|"No (current release)"| ERR["Returns INVALID_ARGUMENT for non-'*' domains"]
    CHECK -->|"Yes (target prod)"| PROD["Hardened Agent (*.cymbal.example)"]
    PROD --> RUN["Run + Result Accessor (.result())"]
    RUN --> AUDIT["Persist usage telemetry + parsed tool-observation steps"]
```

## 3. Gherkin Scenarios

```gherkin
Feature: Securing and Hardening Agents for Production

  Scenario: Per-source tokens contain reads strictly to mounted buckets
    Given a sandbox mounted only with source gs://cymbal-sales
    When the agent reads from gs://cymbal-sales
    Then the read succeeds using the source-scoped token
    And attempting to read gs://cymbal-hr fails containment

  Scenario: REST PATCH base_environment must resend existing sources
    Given an agent with gcs source gs://cymbal-sales mounted
    When PATCH ?update_mask=base_environment omits sources
    Then existing sources are wiped
    And resending existing sources preserves the mount

  Scenario: Current release rejects non-wildcard domains with INVALID_ARGUMENT
    Given current-release mode where allow_specific_domains is false
    When PATCH sets network allowlist to {"domain": "*.cymbal.example"}
    Then the API raises INVALID_ARGUMENT
    And when domain-level allowlisting is enabled, "*.cymbal.example" succeeds

  Scenario: Platform limits enforce identifier length and list page size
    Given an agent id exceeding 63 characters or list page_size > 100
    When creating or listing agents
    Then validation rejects the out-of-bounds input

  Scenario: Defensive result accessor and audit log capture decision provenance
    Given a failed LRO operation and a successful run with tool steps and usage
    When calling op.result() on the failed operation
    Then it raises OperationFailedError instead of returning a partial object
    And the successful run's AuditRecord preserves usage telemetry and tool observations
```
