# How Google Cloud Meters AI: The Four Categories of Metering Consumption

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Foundations of GenAI unit economics`)
> **Lesson:** 3 — How Google Cloud meters AI: the four categories of metering consumption

## Purpose of This Document

Because managed GenAI APIs feel similar to standard REST or predictive-ML endpoints, it is tempting to assume they bill like flat per-request services. In reality, a single multi-step agent turn triggers diverse underlying compute, memory, storage, and search operations—each priced along a completely different meter. Since raw dollar rates fluctuate frequently while Google Cloud's **metering categories** and relative model tiers remain durable, mastering **what is metered** and **what drives consumption** is the foundational skill of GenAI cost architecture.

---

## What This Document Covers

1. **Why GenAI Costs Behave Differently From Predictive ML:** Accelerator reservation, per-token variable outputs, and trajectory variability in multi-step agents.
2. **The Four Categories of AI Metering Consumption:** **Token-based**, **(Compute & Memory) Resource-based** (`Scale-to-zero` vs. `Always-on`), **Provisioned resource** (`GSU`), and **Seat-based**—plus the optimization lever unique to each.
3. **Multi-Category Mapping & SKU Behavior:** How **Required**, **Optional**, and **Incidental** overlaps generate distinct billing SKUs for a single AI product.
4. **End-to-End Walkthrough (`Cymbal Support` Agent):** Mapping every layer of a real customer-support agent onto its underlying meters—including how tool calls generate cost without a separate tool fee.
5. **Bridging to `agents-cli` & Applying From Scratch:** Translating multi-meter visibility into ADK 2.0 architectures and offline BOM verification.

---

## 1. Why GenAI Costs Behave Differently From Traditional ML and APIs

Although a generative endpoint accepts JSON and returns JSON just like a traditional predictive-ML API, its underlying resource profile is radically different for three reasons:

1. **Frontier models are huge:** Large foundation models demand massive dedicated accelerators (TPUs and GPUs) and memory. Regions cannot always autoscale them instantaneously on demand, so cloud providers allocate fixed compute capacity upfront—even when exposing on-demand endpoints (which also makes strict tail latency SLOs harder to guarantee).
2. **Output length varies per request:** A tabular predictive endpoint executes a fixed-cost forward pass every time. By contrast, a generative model may emit 20 tokens on one query and 1,500 tokens on the next—and **every generated output token is another inference step**. That is why billing tracks tokens rather than flat requests.
3. **GenAI agents multiply variability:** Moving from deterministic ML pipelines to bounded single-step agents and finally to autonomous **multi-agent systems** means the system dynamically plans trajectories, chooses different tools/subagents per input, varies turn counts across conversations, and spans multiple modalities—making upfront runtime bounds much harder to forecast.

**Core rule:** Anchor cost engineering on **metering categories** and durable **relative cost ratios** (e.g., *Pro costs several times more per token than Flash*) rather than memorizing fleeting list prices. Look up exact dollar figures on official Gemini platform pricing pages or the Google Cloud Pricing Calculator only when producing final estimates.

---

## 2. The Four Categories of AI Metering Consumption

Virtually every Google Cloud AI capability bills through one of four metering categories. Because each category obeys different economics, each demands a different optimization mindset:

| Metering Category | Billable Unit & Mechanics | Concrete Examples | Primary Optimization Focus |
| :--- | :--- | :--- | :--- |
| **1. Token-based metering** | Priced per **million tokens** processed (and equivalent multimodal encoders/decoders: per generated image, per second of video, or per thousand grounding requests). Supports service tiers such as regular **PayGo**, **Priority PayGo**, and **Flex/Batch PayGo**. | Gemini model inference calls (`input`, `cached`, `output` tokens), multimodal media generation. | Manage token counts (context pruning, concise prompts/outputs) and balance quality vs. cost across model tiers (`Pro` vs. `Flash`). |
| **2. Resource-based metering** *(Compute & memory)* | Priced per **node-hour** or **vCPU-hour + GiB-hour** for provisioned/autoscaled execution. Splits into **Scale-to-zero** (compute shuts off when idle, e.g., **Cloud Run**) and **Always-on** (minimum nodes kept running continuously, e.g., **GKE** or serving indexes). | **Vector Search** serving nodes, **Agent Runtime** execution compute/memory. | Right-size serving node counts and choose deliberately between **Scale-to-zero** vs. **Always-on** based on traffic continuity. |
| **3. Provisioned resource metering** | Reserved model throughput committed over a term, billed per **Generative AI Scale Unit (GSU)**. | **Provisioned Throughput** for predictable steady-state Gemini workloads. | Right-size reserved baseline GSUs vs. letting burst peaks spill onto token-based PayGo. |
| **4. Seat-based metering** | Fixed monthly subscription **per licensed user**, independent of individual prompt volume (up to fair-use thresholds). | **Gemini** user/enterprise workstation editions for staff. | **Management and governance** (auditing who truly needs licenses or seat allocations) rather than prompt/code optimization. |

---

## 3. When One Product Maps to Multiple Categories (SKU Splitting)

A single Google Cloud AI product can consume resources across more than one metering category in three distinct ways—and when a product spans multiple consumption options, it appears on your invoice as **separate SKUs (one SKU per metering category)**:

| Overlap Type | How It Happens | Concrete Examples |
| :--- | :--- | :--- |
| **Required** | A capability inherently consumes multiple distinct resource types simultaneously. | **Explicit context caching** incurs *both* token-count billing and cache storage billing. **Grounding with Google Search** incurs token-based consumption *plus* search/chunk query consumption. |
| **Optional** | You choose between purchasing models for the same underlying capability to fit capacity strategy. | Gemini models billed elastically via **PayGo ("pay as you go")** *or* reserved via **Provisioned Throughput**. |
| **Incidental** | Usage crosses a purchased threshold and spills automatically onto a secondary meter. | Gemini Pro prompt traffic exceeding purchased **Provisioned Throughput** spills automatically onto **PayGo** token billing; heavy per-seat users crossing product thresholds can transition to token-based overage billing. |

---

## 4. Walkthrough: Mapping `Cymbal Support` Across Every Meter

Throughout this course, architectural cost analysis is illustrated using **Cymbal Support**—the internal customer-support agent for fictional online retailer **Cymbal Direct**, built on the Gemini platform (formerly Vertex AI). It answers customer questions using four tools: **`order lookup`**, **`shipment status`**, **`returns`**, and **`escalate-to-human`**.

Trace what happens inside **one customer inquiry** to see why a single agent fans out across **five or six separate billable meters**:

```mermaid
flowchart TD
    Cust["Customer Inquiry -> Cymbal Support"] --> Runtime["Agent Runtime\n(Resource-Based: vCPU-hr + GiB-hr)"]
    Runtime --> Model["Gemini 3.x Model Inference\n(Token-Based: Input + Tool Defs + Output\n— or Provisioned GSU if reserved)"]
    Runtime --> Vec["Vector Search Index\n(Resource-Based: Always-On Serving Nodes)"]
    Runtime --> Ground["Grounding with Google Search\n(Per Search Query + Tokens)"]
    Runtime --> Tools["4 Agent Tools: order lookup, shipment status,\nreturns, escalate-to-human\n(NO separate tool fee — billed via tokens!)"]
    Sup["Human Support Supervisors"] --> Seat["Gemini Licenses\n(Seat-Based: Per User / Month)"]
```

### Component-by-Component Metering Breakdown
1. **Gemini 3.x Model Calls -> *Token-based metering*** (or ***Provisioned resource metering*** if Cymbal reserves steady daytime capacity via Provisioned Throughput, with bursts spilling back to PayGo).
2. **Vector Search Index (product & policy docs) -> *Resource-based metering*** (continuously running serving nodes billed per node-hour).
3. **Agent Runtime hosting -> *Resource-based metering*** (compute and memory consumed while executing).
4. **Grounding with Google Search (general product lookups) -> *Token + per-search-query metering*** (distinct from internal Vector Search retrieval).
5. **Human Support Staff Licenses -> *Seat-based metering*** (monthly per-seat Gemini licenses for supervisors).

> [!NOTE]
> **How Tool Calls Affect Your Bill:** Invoking tools such as `order lookup`, `shipment status`, `returns`, or `escalate-to-human` introduces **no separate tool-calling fee** from the Gemini platform. Tools generate inference cost purely through **tokens**: the tool schema definitions sent inside *every* prompt, the tool-call arguments emitted as output tokens, and the JSON results fed back into context as input tokens.

---

## 5. Bridging Metering Visibility to `agents-cli` & ADK 2.0

Every `agents-cli` stage maps cleanly onto these four metering buckets:
- **Token-based visibility (`google-agents-cli-eval`):** `hillclimb.md` (*Cost or latency goal*) specifically targets tool-definition and payload tokens—recommending trimming unused tool schemas (`Tool count`) and pruning returned JSON fields (`Tool output size`) precisely because tool calls bill purely through prompt/output tokens on every turn.
- **Resource-based runtime hosting (`google-agents-cli-deploy`):** Selecting Cloud Run (**Scale-to-zero**) vs. GKE / continuously warm agent containers (**Always-on**) determines whether idle periods cost zero compute or retain a baseline node-hour floor.
- **Multi-product observability (`google-agents-cli-observability`):** Emitting OpenTelemetry spans across model calls, RAG queries, and runtime turns links SKU-level cloud bills back to the exact agent components driving spend.

---

## 6. Applying These Principles From Scratch in Any New Project

Before coding or pricing a new agentic architecture, map its billable meters cleanly:

1. **Tag Every Architecture Block With Its Metering Category First:**
   - On your initial system diagram (and inside SDD design notes), label every service box as `Token-based`, `Resource-based (Scale-to-zero vs. Always-on)`, `Provisioned (GSU)`, or `Seat-based`, flagging any **Required / Optional / Incidental** overlaps so no SKU surprises finance later.
2. **Design Tool Schemas & Payloads as Token Multipliers:**
   - Treat every tool docstring and verbose JSON return payload as recurring per-turn input tokens (`D.U.M.B.` tool design directly cuts your token meter).
3. **Define Metering Bounds in Gherkin Behavioral Specs:**
   - Capture multi-turn trajectory caps, allowed search grounding triggers (e.g., *only invoke live Google Search when internal Vector Search confidence is low*), and runtime scaling choices (`Scale-to-zero` vs. `Always-on`) as testable `Given / When / Then` requirements.
4. **Build Offline BOM Estimators Tested With Deterministic Fixtures:**
   - Write offline `unittest` scripts that take mock trace distributions (turns/query, tokens/turn, grounding calls, node-hours, seats) and verify multi-category SKU rollups—keeping unit-cost math deterministic and independent from mutable regional price sheets.
