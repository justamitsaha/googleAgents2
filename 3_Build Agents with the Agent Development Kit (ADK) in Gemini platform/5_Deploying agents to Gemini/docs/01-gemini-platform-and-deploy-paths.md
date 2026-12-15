# Gemini Platform Pillars & Deployment Paths

## Platform Pillars
| Pillar | Component | Role |
|---|---|---|
| **Build** | ADK | Code-first framework defining agent behavior |
| **Scale** | Agent Runtime *(formerly Agent Engine)* | Managed runtime handling scaling, cold starts, sessions, and networking |
| **Govern** | Agent Registry | Central catalog of approved agents, tools, and MCP servers |
| **Optimize** | Eval / Observability / Simulation | Post-deployment quality tracking and tuning |

- **Gemini web app**: Separate end-user product. Deploying to Agent Runtime does **not** automatically register an agent in Gemini (and Gemini registration is separate from Agent Registry).

## Deploying to Agent Runtime (`reasoningEngine`)
- Multi-agent trees rooted at `root_agent` deploy as **one** `reasoningEngine` resource (`projects/PROJECT_ID/locations/LOCATION/reasoningEngines/RESOURCE_ID`).
- Prerequisites: billing-enabled GCP project, Agent Platform + Cloud Resource Manager APIs, authenticated `gcloud`, standard ADK directory.

### Three Deployment Paths
1. **ADK CLI** (direct parameter control):
   ```bash
   adk deploy agent_engine --project=$PROJECT_ID --region=$LOCATION_ID --display_name="Support Coordinator" support_agent
   ```
2. **Agents CLI**: Scaffolds CI/CD pipelines + Terraform IaC, then deploys the same `reasoningEngine`.
3. **SDK (`client.agent_engines.create`)** (fine-grained control):
   - Sources: in-memory agent, local source/Dockerfile (no GCS needed), Artifact Registry container image, or connected Git repo (Developer Connect).
   - Config options: scaling (`min_instances`, `max_instances`, `resource_limits`), identity/secrets (custom SA + Secret Manager), networking/compliance (Private Service Connect + CMEK).
   - `remote_agent.api_resource.name` returns the `reasoningEngine` resource path.
