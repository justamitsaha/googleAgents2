# Deploying & Registering ADK Agents in Gemini Specification

## 1. Background
- **Purpose**: Model the end-to-end promotion path from local ADK `root_agent` tree → Agent Runtime `reasoningEngine` (`adk deploy agent_engine`, `agents-cli`, or `client.agent_engines.create`) → Discovery Engine registration in Gemini (enforcing region compatibility, cross-project Service Agent IAM, routing `description`, and org sharing ACLs).

## 2. Deployment & Registration Flow

```mermaid
flowchart LR
    ADK["ADK Project (root_agent + sub_agents)"] -->|"CLI or client.agent_engines.create"| RE["Agent Runtime: reasoningEngine (single deployed unit)"]
    RE --> REG_CHK{"Region & Cross-Project IAM valid?"}
    REG_CHK -->|"Mismatch / missing role"| ERR["Reject registration"]
    REG_CHK -->|"Valid"| GEM["Discovery Engine: Register in Gemini (displayName + description)"]
    GEM --> SHARE["Share via Email / Group / WIF Pool / All Users"]
```

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for deployment & registration simulation |
| `google-agents-cli` | `1.18.0` | CI/CD + Terraform scaffolding & `agents-cli deploy` pipeline |
| Agent Runtime Resource | `projects/<project>/locations/<region>/reasoningEngines/<id>` | Single unit hosting `root_agent` + `sub_agents` |
| Gemini Registration API | Discovery Engine (`adkAgentDefinition.provisionedReasoningEngine`) | See `configs/deploy_payload_example.json` |

## 4. Technical Design

### Deployment & Registration Contracts (`deploy_pipeline.py`)
1. **`AgentTree` & `AgentRuntimeDeployer`:**
   - Wraps `root_agent` plus all `sub_agents` into a single `ReasoningEngineResource`.
   - Validates `source_kind` in `VALID_SOURCE_KINDS = {"in_memory", "local_source", "container_image", "git_repo"}` and scaling bounds (`min_instances >= 0`, `max_instances >= 1`, `min_instances <= max_instances`).
2. **`is_region_compatible(app_location, agent_region)`:**
   - `"global"` apps accept any region; `"us"` apps require `us-*` regions.
3. **`GeminiRegistrationService`:**
   - Requires Gemini Admin permission, Discovery Engine API enabled, non-empty routing `description`, region compatibility, and `roles/discoveryengine.serviceAgent` on the hosting project whenever `agent_project != app_project`.
   - `share()` binds registered agents to `"user_email"`, `"group_email"`, `"workforce_identity"`, or `"all_users"`.

## 5. Gherkin Scenarios

```gherkin
Feature: Deploying ADK Agents to Agent Runtime and Gemini

  Scenario: Multi-agent tree deploys as a single reasoningEngine unit
    Given a coordinator root_agent with billing, shipping, and returns sub_agents
    When deployed to Agent Runtime in project "cymbal-agents" and region "us-central1"
    Then a single reasoningEngine resource path is created hosting the full agent tree

  Scenario: SDK client.agent_engines.create validates source types and scaling limits
    Given an AgentRuntimeDeployer with min_instances > max_instances or invalid source type
    When deploying via client.agent_engines.create
    Then validation raises ValueError
    And valid configs with in_memory, local_source, container_image, or git_repo succeed

  Scenario: Gemini registration enforces region compatibility
    Given a Gemini app in location "us"
    When registering a reasoningEngine deployed in "europe-west1"
    Then registration fails with a region mismatch error
    And a reasoningEngine in "us-central1" or any region under a "global" app succeeds

  Scenario: Cross-project registration requires Discovery Engine Service Agent role
    Given an agent hosted in "cymbal-agents" and a Gemini app in "cymbal-enterprise-app"
    When registering without roles/discoveryengine.serviceAgent granted on "cymbal-agents"
    Then registration raises PermissionError
    And granting that role allows cross-project registration

  Scenario: Registered agent shares access across email, WIF pools, and all-users
    Given a registered Gemini agent with a non-empty routing description
    When sharing with user email, Workforce Identity Federation pool, and org-wide all_users
    Then all authorized principals appear in the sharing ACL
```
