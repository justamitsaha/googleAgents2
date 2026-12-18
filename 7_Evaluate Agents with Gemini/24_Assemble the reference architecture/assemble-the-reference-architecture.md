# Assemble the Reference Architecture

## Purpose of This Document

Individual capabilities like trace capture, user simulation, metric registries, offline grading, online drift alerts, loss clustering, and prompt optimization solve narrow problems in isolation—**their real power comes from chaining them into a closed Quality Flywheel**. This capstone guide unites every feature from the course into one cohesive **Gemini Platform Reference Architecture**, explains what turns a one-way pipeline into a self-reinforcing flywheel, clarifies how **local build-time ADK evaluation** and **BigQuery Agent Analytics** (`AI.GENERATE` and GQL context graphs) extend the managed loop, and provides a template to plan one complete lap for your own agent.

## What This Document Covers

1. **From One-Way Pipeline to Closed Quality Flywheel:** Why registering optimized agent versions back into the **Agent Registry** closes the continuous quality loop.
2. **Stage-by-Stage Mapping Across the Reference Architecture:** Connecting local build-time ADK checks, telemetry, scenario/simulator generation, Metric Registry, offline/online evals, Failure Clusters, and optimization.
3. **Extending the Loop With BigQuery Agent Analytics:** Joining quality with cost and business outcomes, generating root-cause narratives via `AI.GENERATE`, and querying decision context graphs with GQL.
4. **Planning One Quality Flywheel Lap on Your Own Agent:** Setting explicit "good enough" stopping bars and mapping each stage before writing or tuning code.
5. **Applying These Principles From Scratch in Any New Project:** Practical blueprint to stand up the complete architecture cleanly from day one.

---

## 1. What Makes the Reference Architecture a Flywheel

A naive evaluation setup runs tests once before launch as a one-way gate. A **Quality Flywheel** feeds every production signal and cluster diagnosis straight back into the next registered version—so the verification re-run that confirms an instruction fix becomes the opening baseline of the next quality lap:

- **Build-time local loop (`ADK` / `agents-cli eval run`):** Runs on your developer machine *before* deployment, catching prompt, tool, and trajectory bugs cheaply before promoting artifacts into the managed cloud platform.
- **Managed Gemini platform flywheel:** Once deployed and registered in the **Agent Registry**, captured telemetry drives scenario generation, metric grading, live drift alerts, semantic Failure Clusters, and instruction optimization—looping updated agent versions right back into evaluation.

```mermaid
flowchart TB
    Local["1. Local Build-Time Eval\n(ADK / agents-cli eval run)"] --> Deploy["2. Deploy & Register\nin Agent Registry"]
    Deploy --> Tele["3. Instrument & Capture Telemetry\n(Cloud Trace + Cloud Logging + BigQuery Plugin)"]
    Tele --> Cases["4. Generate Cases\n(Scenario Generation + User Simulator + Prod Triage)"]
    Cases --> Metrics["5. Define Metrics\n(Metric Registry: Predefined + Custom)"]
    Metrics --> Offline["6. Offline Evaluation\n(Before Release & Same-Suite Re-Run)"]
    Deploy --> Online["LIVE Monitors & Drift Alerts\n(Sampling + Cloud Monitoring Policies)"]
    Online --> Triage["7. Examine Reports & Traces\n(Summary -> Per-Case -> Root Turn)"]
    Offline --> Triage
    Triage --> Cluster["8. Automatic Loss Analysis\n(Failure Clusters / generate_loss_clusters)"]
    Cluster --> Optimize["9. Optimize Agent Instructions\n(SDK / ADK Tooling)"]
    Optimize -->|"10. Register New Version\n& Re-Run Same Suite"| Deploy
    Tele -.->|"BigQuery Warehouse"| BQ["BigQuery Analytics\nJoin Cost/Tenants/KPIs | AI.GENERATE | GQL Context Graph"]
```

---

## 2. Stage-by-Stage Feature Map

| Flywheel Stage | Platform / CLI Mechanism | Core Output or Artifact |
| :--- | :--- | :--- |
| **Build-time pre-deploy** | Local ADK testing (`agents-cli eval run`) | Verified local traces, per-case scores, and CI pass gates before deploying |
| **Registry & Deployment** | Agent Engine + **Agent Registry** | Versioned `v1`, `v2`, ... agent entries enabling direct apples-to-apples comparison |
| **Runtime Telemetry** | Cloud Trace + Cloud Logging (`gen_ai.*` attrs) | Ordered spans, `invoke_agent` / `conversation.id`, and inference input/output payloads |
| **Case Creation** | Scenario Generation + **User Simulator** | Multi-turn synthetic conversations plus sanitized real-world regression cases |
| **Grading Standards** | **Metric Registry** | Reusable predefined (`Safety`, `Agent Hallucination`, `Agent Multi-Turn Task Success`) and custom code/LLM metrics |
| **Offline & Online Scoring** | **Experiments** + **Online Monitors** + Alerting | Pre-release pass gates, live sampled time-series dashboards, and Cloud Monitoring notifications |
| **Diagnosis & Clustering** | Trace Inspection + **Automatic Loss Analysis** | Semantic **Failure Clusters** (`category`, `loss pattern`, `rationale`) backtracked to root turns |
| **Optimization & Re-Verify** | SDK / ADK instruction optimization | Updated system instructions re-registered and re-evaluated on the **exact same suite** |

---

## 3. Beyond Trace Grading: BigQuery Agent Analytics

While the Gemini platform grades traces and clusters failures natively, adding the **`BigQueryAgentAnalyticsPlugin`** mirrors every conversation event into your own BigQuery warehouse. **The platform grades the trace; BigQuery lets you ask anything else about it:**

- **Correlate quality with unit economics & KPIs:** Join evaluation scores (`AI.SCORE`) with `usage_total_tokens`, `total_ms` latency, customer tier, or checkout/resolution outcomes.
- **Automated root-cause narratives (`AI.GENERATE`):** Run **`AI.GENERATE`** over failed session logs to synthesize human-readable incident summaries directly inside SQL workflows.
- **Decision Context Graphs (`GQL`):** With the open-source SDK, materialize a structured **context graph** of how the agent moved across prompts, tools, and state transitions, then query patterns across thousands of sessions using **GQL**.

---

## 4. Planning One Quality Flywheel Lap for Your Own Agent

Before touching prompts or tools, write down a concrete **one-lap plan** covering every link in the chain:

1. **Success bar ("What good enough looks like"):** Define numeric thresholds across target metrics (plus held-out test split and latency/token caps) upfront so you know exactly when to stop iterating.
2. **Telemetry contract:** Specify which `gen_ai.*` span attributes (`gen_ai.agent.name`, `gen_ai.conversation.id`, message content tier) and BigQuery sinks (`BigQueryAgentAnalyticsPlugin`) are enabled.
3. **Dataset strategy:** List your seeded golden cases, Scenario Generation parameters, User Simulator `max_turns` / non-prod tool guards, and holdout cases.
4. **Metric Registry selections:** Lock the shared predefined and custom code/LLM metrics used consistently across local CI, managed offline experiments, and LIVE online monitors.
5. **Monitoring, clustering & verification rule:** Define your online monitor sampling cap, alert policy owner/channel, loss-cluster prioritization (weakest metric first), and the mandatory **same-suite verification re-run** that closes the lap.

---

## 5. Applying These Principles From Scratch in Any New Project

To assemble this full Quality Flywheel in any new agent project:

1. **Establish the Telemetry Contract First:** Ensure every agent run exports `gen_ai.agent.name` and `gen_ai.conversation.id` cleanly (plus `BigQueryAgentAnalyticsPlugin` for warehouse joins) so neither offline evaluators nor online monitors ever hit silent empty dashboards.
2. **Gate Locally Before Promoting to Managed Registry:** Run `agents-cli eval run` and `unittest` checks locally first, then register versioned builds in the **Agent Registry** (`v1`, `v2`).
3. **Share One Metric Set Across Offline & Live Traffic:** Reuse the same Metric Registry definitions in pre-deploy experiments and sampled `OnlineEvaluator` monitors so scores stay directly comparable.
4. **Fix Clusters at the Instruction Layer and Prove It on Identical Cases:** Prioritize the lowest-scoring metric's Failure Cluster, refine general behavioral rules (no prompt leakage), and require improvements across both the seeded suite and a held-out split before finishing the lap.
5. **Define Your Stop Thresholds Before Starting:** Agree upfront on numeric quality, safety, cost, and latency targets so optimization ends cleanly with verified production readiness.
