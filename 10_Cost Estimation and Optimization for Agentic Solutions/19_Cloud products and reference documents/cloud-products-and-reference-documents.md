# Cloud Products and Reference Documents

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Governance, tracking, and control`)
> **Lesson:** 19 — Cloud products and reference documents

## Purpose of This Document

Because Google Cloud generative AI pricing, GSU throughput tables, quota limits, and supported features change rapidly across regions and model releases, architectural fluency depends on **knowing how products are metered** *and* **knowing exactly which official document to check before quoting numbers or locking capacity**. This guide organizes every official Google Cloud reference product and documentation page covered across this course by **engineering lifecycle purpose**, explains *what* each reference verifies, and shows how to keep cost estimators anchored to live source-of-truth specs rather than stale point-in-time screenshots.

---

## What This Document Covers

1. **Pricing & Estimation Sources:** Official Gemini platform rate cards, Google Cloud Pricing Calculator, and the GSU price estimator.
2. **Consumption Tiers, Endpoints & Quotas:** Official documentation governing `Standard / Priority / Flex / Batch` options, global vs. regional endpoints, Dynamic Shared Quota, and context caching.
3. **Agent Infrastructure & Generative Media:** Official docs for `Agent Runtime`, `Vector Search` autoscaling, `Gemini Enterprise`, and `Imagen` / `Veo` metering.
4. **FinOps Governance & Telemetry:** Billing budgets, BigQuery exports, `AI Cost Summary Agent`, `Cloud Trace`, `Cloud Monitoring`, and the **Google Cloud Architecture Framework: AI/ML cost optimization**.
5. **Bridging Reference Verification to `agents-cli` & Applying From Scratch:** Keeping externalized regional rate cards auditable and testing config drift offline.

---

## 1. Official Reference Architecture Map

Rather than remembering unstable unit rates, map every decision during estimation, architecture review, and post-launch FinOps directly to its primary Google Cloud documentation source:

```mermaid
flowchart TD
    Stage1["1. Estimate & Size\n(Pricing + Calculator + GSU Estimator)"] --> Stage2["2. Architect Runtime & Data\n(Agent Runtime + Vector Search + Caching)"]
    Stage2 --> Stage3["3. Configure Serving & Guardrails\n(Consumption Tiers + Endpoints + Quotas)"]
    Stage3 --> Stage4["4. Monitor, Attribute & Govern\n(Budgets + BigQuery Export + Trace/Monitoring + AI Summary)"]
```

---

## 2. Pricing & Capacity Estimation References

Consult these sources whenever translating metered token/compute volumes into currency estimates or GSU reservations:

| Product / Concept | What to Verify Here Before Quoting | Official Reference |
| :--- | :--- | :--- |
| **Gemini platform pricing** | Current per-1M-token rates (`input`, `cached`, `output`/`thinking`), `~200K` context threshold cliffs, multimodal surcharges, and grounding query rates. | [Gemini platform pricing](https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing) |
| **Google Cloud Pricing Calculator** | Interactive total-cost modeling across compute, storage, networking, and AI SKUs per region. | [Google Cloud Pricing Calculator](https://cloud.google.com/products/calculator) |
| **Provisioned Throughput & GSU Estimator** | Model-specific throughput-per-GSU conversion rates, reservation terms, and real-time monthly reservation cost. | [Provisioned Throughput docs](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/provisioned-throughput) · [GSU price estimator](https://console.cloud.google.com/vertex-ai/provisioned-throughput/price-estimate) |
| **Imagen & Veo generative media** | Per-image (by resolution) and per-second generated video rates when workflows step beyond text tokens. | [Vertex AI Generative AI pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing) |

---

## 3. Consumption Options, Endpoints, Quotas & Caching

Verify exact operational constraints, multipliers, and eligibility limits at the API configuration layer:

| Product / Concept | What to Verify Here Before Deploying | Official Reference |
| :--- | :--- | :--- |
| **Consumption options** | Current multipliers, internal SLOs, and API semantics for **`Standard`**, **`Priority`**, **`Flex`**, and **`Batch`**. | [Gemini platform consumption options](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/deploy/consumption-options) |
| **Global vs. regional endpoints** | Endpoint availability, data-residency boundaries, and routing pricing differences. | [Global and regional endpoints](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/locations) |
| **Dynamic Shared Quota & Quotas** | Default RPM/TPM behaviors, Dynamic Shared Quota pooling, and consumer quota override procedures. | [Dynamic Shared Quota](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/resources/dynamic-shared-quota) · [Gemini platform quotas](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/quotas) |
| **Context caching** | Implicit vs. explicit caching rules, minimum token counts (`~4,096`), TTL boundaries, and service-tier exclusions (`Flex`/`Batch`). | [Context caching overview](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/context-cache/context-cache-overview) |

---

## 4. Agent Runtime, Retrieval & Platform Subscriptions

Check the surrounding runtime, vector infrastructure, and seat-licensed product specs whenever sizing multi-component agent solutions:

| Product / Concept | What to Verify Here Before Sizing | Official Reference |
| :--- | :--- | :--- |
| **Agent Runtime** | Resource-based compute/memory metering (`vCPU-hr` / `GiB-hr`), code-execution sandboxes, Sessions, and Memory Bank free/paid tiers. | [Agent Runtime (Agent Engine) overview](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/agent-engine/overview) |
| **Vector Search & autoscaling** | Serving node types, index build/storage fees, and `min`/`max` autoscaling replica configuration vs. HA SLA floors. | [Vector Search overview](https://docs.cloud.google.com/vertex-ai/docs/vector-search/overview) · [Autoscaling docs](https://docs.cloud.google.com/vertex-ai/docs/predictions/autoscaling) |
| **Gemini Enterprise** | Seat-based workstation licensing, plan inclusions, and governance options for human supervisors/operators. | [Gemini Enterprise](https://cloud.google.com/gemini-enterprise) |

---

## 5. FinOps Governance, Tracking, Observability & Best Practices

Pair financial billing visibility with trace telemetry and Google Cloud's official FinOps architecture patterns:

| Product / Concept | What to Verify Here During Operations | Official Reference |
| :--- | :--- | :--- |
| **Budgets & BigQuery Billing Export** | Setting actual/forecast thresholds, Pub/Sub alerts, and enabling `Standard` / `Detailed` / `FOCUS` exports to BigQuery. | [Cloud Billing budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets) · [Export billing data to BigQuery](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery) |
| **AI Cost Summary Agent** | Zero-SQL AI spend triage by API key, project, or service inside Cloud Billing *(remember to verify responses)*. | [AI Cost Summary Agent](https://docs.cloud.google.com/billing/docs/how-to/gemini/ai-cost-summary) |
| **Cloud Trace & Cloud Monitoring** | Tracing `call_llm` / `execute_tool` fan-out spans, tracking PT utilization, and monitoring `token_count` metrics. | [Cloud Trace docs](https://cloud.google.com/trace/docs) · [Cloud Monitoring docs](https://cloud.google.com/monitoring/docs) |
| **AI/ML Cost Optimization Framework** | Google Cloud's overarching architectural guidance for sustainable AI/ML FinOps. | [Architecture Framework: AI/ML cost optimization](https://cloud.google.com/architecture/framework/perspectives/ai-ml/cost-optimization) |

---

## 6. Bridging Reference Hygiene to `agents-cli` & Applying From Scratch

Notice how `agents-cli` intentionally enforces the exact same separation between stable metering logic and external pricing sources (`google-agents-cli-eval/references/hillclimb.md` & `google-agents-cli-observability/references/verify-and-debug.md`): cost calculations always multiply observed `prompt`/`output`/`thinking`/`cached` token totals by live model list prices **and explicitly label dollar results as point-in-time estimates**.

### Applying These Principles From Scratch in Any New Project
1. **Store Rate Tables as Versioned, Dated Configs (`rates.json` / `rates.yaml`):** Never hardcode `$/1M token` constants inside Python logic or SDD tests. Attach `effective_date`, `region`, `model`, and exact source documentation links alongside rate tables so periodic audits take minutes.
2. **Capture Reference Verification Gates in Specs (SDD & Gherkin):** Require architecture/PR checklists (`Given a new model tier or endpoint region -> Verify eligibility for context caching and current multipliers against official docs before merge`).
3. **Keep Estimators Deterministic & Tested Offline With `unittest`:** Write offline `unittest` suites validating that your cost calculator loads regional rate tables cleanly, rejects expired/missing pricing metadata, and separates metered unit outputs (`tokens`, `vCPU_hours`, `events`) from volatile currency multipliers.
