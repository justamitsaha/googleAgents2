# Tracking and Attributing Spend

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Governance, tracking, and control`)
> **Lesson:** 17 — Tracking and attributing spend

## Purpose of This Document

Without structured cost attribution, generative AI spending collapses into a single opaque invoice line—making it impossible to tell which team, environment, use case, or feature caused a spike or whether optimization work paid off. Yet agentic workloads face a subtle billing boundary: **Google Cloud Billing reports spend at the SKU, label, and model-tier level—not per individual user conversation**. This guide explains how to enforce a disciplined **provisioning-time labeling taxonomy**, export granular billing data (`Standard`, `Detailed`, `FOCUS`) into **BigQuery**, leverage the **AI Cost Summary Agent** safely, and bridge billing's **granularity gap** using OpenTelemetry trace/sink telemetry.

---

## What This Document Covers

1. **Disciplined Labeling Taxonomy & Enforcement:** Tagging resources at creation (`environment`, `team`, `cost-center`, `application`, `model-name`, `use-case`), respecting the **`64`-label limit** and **`~1-hour` propagation delay**, and preventing drift with **OrgPolicy** or **Terraform Policy Validation**.
2. **Cloud Billing Export to BigQuery (`Standard`, `Detailed`, `FOCUS`):** Moving resource- and label-level billing rows into SQL/BI dashboards—and separating free export from BigQuery storage/query spend.
3. **The Agentic Granularity Limit:** Why SKU-level billing exports cannot isolate the cost of an individual customer conversation on their own.
4. **AI Cost Summary Agent:** Zero-SQL FinOps entry point segmented by API key, project, or service—and why its recommendations require verification.
5. **Bridging Per-Conversation Attribution With `agents-cli` (`google-agents-cli-observability`) & Applying From Scratch:** Joining `gen_ai_conversation_id` telemetry sinks with reconciled Cloud Billing exports and validating label/estimator logic offline.

---

## 1. Labels, Taxonomies, and Provisioning-Time Governance

A cloud resource label is only useful if applied consistently *before* traffic starts flowing. Establish a shared organizational taxonomy covering core attribution dimensions:
- **`environment`** (`dev`, `staging`, `prod`)
- **`team`** and **`cost-center`**
- **`application`** (for example, `cymbal-support`)
- **`model-name`** and **`use-case`** (`live-chat`, `nightly-summary`, `eval-judge`)

```mermaid
flowchart LR
    IaC["Provisioning Time\n(OrgPolicy + Terraform Policy Validation)"] -->|"Applies <= 64 Labels\n(~1h BigQuery Propagation)"| Res["Cloud Resources\n(Projects, Vector Search, Runtime)"]
    Res -->|"Free Billing Export\n(Standard / Detailed / FOCUS)"| BQ["BigQuery Billing Tables\n(SKU, Label & Model-Tier Granularity)"]
    BQ --> BI["Datastudio / Looker BI Dashboards"]
    BQ --> AI["AI Cost Summary Agent\n(Zero-SQL Overview: Verify Responses)"]
    Res -->|"Agentic Attribution Gap:\nNeed Per-Conversation Cost"| OTel["OpenTelemetry Traces & Sink Table\n(gen_ai_conversation_id + Token Counts)"]
```

### Three Operational Limits & Rules to Design Around
1. **`64` labels maximum per resource:** Keep key sets concise and standardized rather than encoding transient request attributes as cloud resource labels.
2. **Roughly `1-hour` propagation delay:** Newly attached labels do not appear instantaneously in BigQuery billing tables—do not treat missing first-hour test tags as broken pipelines.
3. **Enforce labels at provisioning time (`OrgPolicy` / `Terraform Policy Validation`):** Retrofitting labels onto live resources leaves permanent gaps in historical billing records. Enforce mandatory keys declaratively at creation via **OrgPolicy** or **Terraform Policy Validation** so label schemas cannot drift.

---

## 2. Cloud Billing Export to BigQuery and the Granularity Limit

To slice GenAI expenses accurately, enable **Cloud Billing export to BigQuery** per billing account. Google Cloud offers three export tiers:
- **Standard usage cost:** Account/project/SKU-level spend summaries.
- **Detailed usage cost:** Adds **resource- and label-level fields**, allowing SQL grouping by `application`, `team`, `environment`, and `use-case`.
- **FOCUS:** FinOps Open Cost and Usage Specification format for standardized multi-cloud reporting.

Once data lands in BigQuery, teams build **Datastudio** (Looker Studio) dashboards over the tables for engineering and FinOps reviews. *(Note: enabling billing export itself is **free**, while storing and querying those tables inside BigQuery incurs standard BigQuery storage and query charges.)*

### The Agentic Granularity Limit
Even with `Detailed` BigQuery exports enabled, **Gemini platform billing exports stop at the SKU and model-tier level—never per individual API inference call or user conversation**:
- Billing tables tell you cleanly what **Cymbal Support** spent this month on `Pro` input tokens, `Flash` output tokens, or `Agent Runtime` compute.
- **Billing tables alone cannot tell you how much Conversation `#8421` cost** or compare the token spend of resolved vs. escalated chats—because model calls inside a shared project collapse into aggregate SKU totals.

Connecting spend to **unit-economic KPIs** (such as cost per resolved customer ticket) requires combining Cloud Billing exports with **application-level telemetry**.

---

## 3. AI Cost Summary Agent (Zero-SQL FinOps Entry Point)

Not every FinOps analyst or engineering manager writes BigQuery SQL. The **AI Cost Summary Agent** is a Gemini-powered widget directly inside the Cloud Billing overview providing a **zero-SQL starting point**:
- Highlights **cost drivers**, **anomalies**, and **optimization recommendations**
- Segments spend by **API key**, **project**, or **service**

**Operational guardrail:** The summary agent covers **only the AI scope** and explicitly displays a **"verify responses"** disclaimer. Treat it as a fast triage lens to spot where to look next—never as an authoritative finance ledger without checking underlying billing tables.

---

## 4. Bridging Per-Conversation Attribution With `agents-cli` (`google-agents-cli-observability`)

Where Cloud Billing hits its SKU-level granularity floor, `agents-cli` observability (`google-agents-cli-observability/references/verify-and-debug.md`, *Tokens and cost*) fills the per-conversation attribution gap:

- **Query the telemetry sink table (not `completions_view`):** For deployed ADK Python agents, inference telemetry writes per-model-call logs containing `labels.gen_ai_conversation_id`, `labels.gen_ai_usage_input_tokens`, and `labels.gen_ai_usage_output_tokens`. Querying the partitioned **sink table** directly sums exact tokens per conversation (`GROUP BY conversation_id`) without double-counting tokens across multi-part rows in `completions_view`.
- **Inspect Cloud Trace model spans & Cloud Monitoring:** For runtimes emitting token attributes on spans (such as ADK Go) or project-wide telemetry, read token attributes directly on `call_llm` spans or track `aiplatform.googleapis.com/publisher/online_serving/token_count` in Cloud Monitoring.
- **Reconcile telemetry estimates against Cloud Billing:** Multiply observed per-conversation tokens by list price (explicitly labeled as **estimates**) to track unit-economic KPIs per workflow/intent, while using Cloud Billing BigQuery exports as the authoritative reconciled monthly invoice.

---

## 5. Applying These Principles From Scratch in Any New Project

Establish complete spend visibility—from SKU invoices down to per-conversation telemetry—when bootstrapping a new agent project:

1. **Freeze Your Labeling Taxonomy Before Deploying Resource #1:**
   - Standardize required label keys (`environment`, `team`, `cost-center`, `application`, `model-name`, `use-case`) well within the `64`-label cap and enforce them in Terraform/CI policy checks before deployment.
2. **Capture Attribution & Unit-KPI Contracts in SDD / Gherkin Specs:**
   - Define both resource-level billing attribution rules (`Given a deployed Vector Search index -> Then required cost-center & environment labels are attached at provisioning`) and conversation-level telemetry requirements (`gen_ai_conversation_id` emitted on every `call_llm` span).
3. **Turn On `Detailed` Billing Export + Telemetry Sinks Immediately:**
   - Pair free `Detailed` (and `FOCUS`) BigQuery billing exports with OpenTelemetry trace/log sinks in dev and production so per-conversation unit KPIs and reconciled SKU bills align from launch day.
4. **Verify Label Policies & Attribution Rollups Offline With `unittest`:**
   - Write offline `unittest` suites validating Terraform/deployment config label completeness (checking required keys and `<= 64` label count) and per-conversation sink-aggregation cost formulas against mock telemetry rows without executing live BigQuery queries.
