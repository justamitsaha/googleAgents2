# Deploying Agents to Gemini

## Purpose of This Document

Shipping an ADK agent to end users across an organization involves two separate steps that developers often confuse: **hosting the runtime container** on Google Cloud (**Agent Runtime**) and **registering/sharing the agent** inside the **Gemini** end-user app. Missing region alignment, cross-project service-account permissions, or a clear routing description causes registration to fail even after a clean deployment.

**The purpose of this document** is to explain how the **Gemini platform's four pillars** fit together, how to deploy a multi-agent `root_agent` tree as a single **`reasoningEngine`** via CLI or SDK, how to register and share that agent in **Gemini (Discovery Engine)** across regions and projects, and how every deployment constraint is modeled and tested offline in this folder.

### What This Document Covers
1. **Gemini Platform Pillars & Why Deploying != Registering**: Separating Build, Scale, Govern, and Optimize from the Gemini web app.
2. **Deploying to Agent Runtime (`reasoningEngine`)**: Prerequisites, single-unit `root_agent` packaging, and choosing between `adk deploy`, `agents-cli`, and `client.agent_engines.create`.
3. **Registering & Sharing in Gemini (Discovery Engine)**: Region rules, routing `description`, cross-project IAM (`Discovery Engine Service Agent`), and sharing ACLs.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`deploy_pipeline.py`](deploy_pipeline.py), [`support_deploy_demo.py`](support_deploy_demo.py), [`configs/deploy_payload_example.json`](configs/deploy_payload_example.json), and [`tests/test_deploy_to_gemini.py`](tests/test_deploy_to_gemini.py).
5. **Local Verification**: Running the offline test suite and promotion demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for safe, repeatable production rollouts.

---

## 1. Gemini Platform Pillars & Separation of Concerns

| Pillar | Component | Responsibility |
|---|---|---|
| **Build** | ADK | Code-first framework defining agent behavior, tools, and workflows |
| **Scale** | **Agent Runtime** *(formerly Agent Engine)* | Managed runtime handling autoscaling, cold starts, sessions, and networking |
| **Govern** | **Agent Registry** | Central catalog of approved agents, tools, and MCP servers |
| **Optimize** | Eval / Observability / Simulation | Post-deployment quality tracking, tracing, and tuning |

> **Key distinction:** The **Gemini web app** is a separate end-user product. Deploying your code to Agent Runtime does **not** automatically publish it in Gemini—and registering an agent in Gemini is separate from cataloging it in Agent Registry.

---

## 2. Deploying to Agent Runtime (`reasoningEngine`)

```mermaid
flowchart LR
    ADK["ADK Project (root_agent + sub_agents)"] -->|"CLI or client.agent_engines.create"| RE["Agent Runtime: reasoningEngine (single deployed unit)"]
    RE --> REG_CHK{"Region & Cross-Project IAM valid?"}
    REG_CHK -->|"Mismatch / missing role"| ERR["Reject registration"]
    REG_CHK -->|"Valid"| GEM["Discovery Engine: Register in Gemini (displayName + description)"]
    GEM --> SHARE["Share via Email / Group / WIF Pool / All Users"]
```

An entire multi-agent tree rooted at `root_agent` deploys as **one** `reasoningEngine` resource (`projects/PROJECT_ID/locations/LOCATION/reasoningEngines/RESOURCE_ID`).

**Prerequisites:** A billing-enabled GCP project, Agent Platform + Cloud Resource Manager APIs enabled, authenticated `gcloud`, and a standard ADK project directory.

### Three Deployment Paths
1. **ADK CLI** *(direct parameter control)*:
   ```bash
   adk deploy agent_engine --project=$PROJECT_ID --region=$LOCATION_ID --display_name="Support Coordinator" support_agent
   ```
2. **Agents CLI (`agents-cli`):** Scaffolds CI/CD pipelines and Terraform IaC (`infra` + `deploy`), then deploys the exact same `reasoningEngine` resource.
3. **Python SDK (`client.agent_engines.create`)** *(fine-grained programmatic control)*:
   - **Four source kinds:** `in_memory` agent, `local_source`/Dockerfile (no GCS bucket needed), `container_image` in Artifact Registry, or `git_repo` via Developer Connect.
   - **Production tuning:** Scaling (`min_instances`, `max_instances`, `resource_limits`), identity & secrets (custom Service Account + Secret Manager), and networking/compliance (Private Service Connect + CMEK).
   - `remote_agent.api_resource.name` returns the full `reasoningEngine` resource path needed for registration.

---

## 3. Registering & Sharing Agents in Gemini

### Registration Prerequisites & Region Compatibility
To register a deployed `reasoningEngine` inside a Gemini app, you need the **Gemini Admin** role, the **Discovery Engine API** enabled, an existing Gemini app, and the deployed `reasoningEngine` path.

- **Region compatibility rule:** A **`us`** Gemini app can only bind agents deployed in a **`us-*`** region (such as `us-central1`); a **`global`** Gemini app accepts agents from any region.

### REST Registration Linkage & Cross-Project IAM
Both the Cloud Console and REST registration (see [`configs/deploy_payload_example.json`](configs/deploy_payload_example.json)) link three critical fields:
- **`displayName`:** User-facing name inside Gemini.
- **`description`:** Read by the Gemini platform model to decide **when** to invoke your agent—keep it clear and accurate.
- **`adkAgentDefinition.provisionedReasoningEngine.reasoningEngine`:** Full resource path of the deployed Agent Runtime unit.
- **Optional user-auth extension:** Add an authorization block only when the agent must act on GCP resources using the end user's own permissions.
- **Cross-project IAM rule:** If the agent's hosting project differs from the Gemini app's project, grant the Gemini service agent the **`Discovery Engine Service Agent`** role (`roles/discoveryengine.serviceAgent`) inside the agent's hosting project.

### Sharing Access Model
Once registered, a Gemini Admin grants scoped access to:
- Individual users or groups by email
- Identities or pools via **Workforce Identity Federation (WIF)**
- All users across the organization (`all_users`)

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the complete promotion pipeline offline:

1. **Deployment & Registration Pipeline ([`deploy_pipeline.py`](deploy_pipeline.py)):**
   - `AgentTree` packages `root_agent` plus `sub_agents` into a single `ReasoningEngineResource`.
   - `AgentRuntimeDeployer.create()` validates `VALID_SOURCE_KINDS` (`in_memory`, `local_source`, `container_image`, `git_repo`) and scaling bounds (`min_instances <= max_instances`).
   - `is_region_compatible()` enforces `"global"` vs. `"us"` → `"us-*"` rules.
   - `GeminiRegistrationService.register()` checks Gemini Admin access, Discovery Engine API status, non-empty routing `description`, region compatibility, and cross-project `roles/discoveryengine.serviceAgent` IAM before building the REST payload.
   - `GeminiRegistrationService.share()` records ACL entries across `user_email`, `group_email`, `workforce_identity`, and `all_users`.
2. **Sample Registration Payload ([`configs/deploy_payload_example.json`](configs/deploy_payload_example.json)):**
   - Shows the canonical `displayName`, `description`, and `adkAgentDefinition.provisionedReasoningEngine.reasoningEngine` JSON structure.
3. **End-to-End Promotion Demo ([`support_deploy_demo.py`](support_deploy_demo.py)):**
   - Deploys a 4-agent customer support tree (`support_coordinator` + `billing_agent`, `shipping_agent`, `returns_agent`) as one `reasoningEngine` in `us-central1`, grants cross-project `Discovery Engine Service Agent` IAM, registers into a `us` Gemini app, and shares with an email group, WIF pool, and `all_users`.
4. **1-to-1 Gherkin Verification ([`tests/test_deploy_to_gemini.py`](tests/test_deploy_to_gemini.py) & [`specs/deploy-to-gemini.md`](specs/deploy-to-gemini.md)):**
   - Tests single-unit `reasoningEngine` deployment, source & scaling bound validation, region mismatch vs. `global` compatibility, cross-project `PermissionError` vs. granted registration, and sharing ACL principals.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and promotion demo:
- **Run all 5 tests:** `python -m unittest discover -s tests -v`
- **Run the deployment & registration demo:** `python support_deploy_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When promoting a new ADK agent to Agent Runtime and Gemini from scratch:

1. **Pass evals before every deploy:** Run `agents-cli eval run` and your unit tests before running `adk deploy` or `agents-cli deploy`.
2. **Keep multi-agent trees rooted at one `root_agent`:** Deploy the coordinator and its sub-agents together as a single `reasoningEngine` unit.
3. **Align regions before deploying:** Verify your target Gemini app's location (`us` vs. `global`) first so you deploy the `reasoningEngine` into a compatible GCP region.
4. **Automate cross-project IAM in Terraform/setup scripts:** Whenever your hosting project != your Gemini app project, grant `roles/discoveryengine.serviceAgent` on the hosting project upfront.
5. **Treat `description` as a routing contract & test config guards offline:** Write a clear routing `description` in your registration payload and validate scaling bounds, source types, region checks, and cross-project permissions with offline tests before live rollout.
