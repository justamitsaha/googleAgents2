# Agent Runtime vs Agent Sandbox Trust Boundary Specification

## 1. Background
- **Purpose**: Model the Scale-pillar trust boundary separating **Trusted Agent Runtime** (developer-reviewed logic, Memory Bank, Sessions, host credentials) from **Isolated Agent Sandbox** (owned by an `AgentEngine` resource, ephemeral up to 14 days, supporting `code_execution` and `computer_use` modes with zero network, zero host env access, cross-sandbox isolation, and fixed pre-installed libraries).

## 2. Trust Boundary Architecture

```mermaid
flowchart LR
    subgraph TRUSTED["Trusted Domain: Agent Runtime"]
        RT["Agent Logic & Reviewed Tools"]
        MEM["Agent Memory Bank + Agent Sessions"]
        SEC["Host Credentials & Internal Services"]
    end

    ENG["Agent Engine (Top-Level Container Resource)"] --> SBX1["Sandbox A: code_execution (<= 14d TTL, 125+ fixed libs)"]
    ENG --> SBX2["Sandbox B: code_execution (Isolated FS/State)"]
    RT -->|"Send untrusted generated code"| SBX1
    SBX1 -.->|"Blocked: No host env, no network, no pip install, no cross-sandbox read"| SEC
```

## 3. Gherkin Scenarios

```gherkin
Feature: Agent Engine Ownership and Sandbox Isolation

  Scenario: AgentEngine must be created before sandboxes and enforces 14-day TTL
    Given an AgentEngine resource owning provisioned sandboxes
    When a sandbox is provisioned at day 0 and checked at day 15
    Then the expired sandbox is cleaned up past the 14-day retention limit

  Scenario: Code Execution sandbox runs math and CSV analysis with pre-installed libraries
    Given a code_execution sandbox with input CSV data
    When executing generated Python code using math and csv modules
    Then it returns exact analytical results without accessing runtime secrets

  Scenario: Sandbox blocks host env access, network egress, and package installs
    Given an active code_execution sandbox while TrustedAgentRuntime holds host secrets
    When generated code attempts to read os.environ, open a network socket, or run pip install
    Then the sandbox blocks each attempt with SandboxSecurityError and keeps runtime intact

  Scenario: Concurrent sandboxes under the same AgentEngine are isolated from each other
    Given Sandbox A and Sandbox B provisioned for two analysts under the same AgentEngine
    When Sandbox A writes "portfolio_a.csv"
    Then Sandbox B cannot see or read "portfolio_a.csv"

  Scenario: AgentSandbox supports code_execution and computer_use modes only
    Given an AgentEngine
    When provisioning with mode "code_execution" or "computer_use"
    Then provisioning succeeds
    And unsupported modes raise ValueError
```
