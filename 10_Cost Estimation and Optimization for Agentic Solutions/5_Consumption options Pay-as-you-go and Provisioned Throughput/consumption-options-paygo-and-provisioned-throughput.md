# Consumption Options: Pay-as-You-Go and Provisioned Throughput

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Foundations of GenAI unit economics`)
> **Lesson:** 5 — Consumption options: Pay-as-you-go and Provisioned Throughput

## Purpose of This Document

Selecting the right model tier and trimming tokens only solves half of a GenAI system's unit economics; **how you purchase model capacity** determines your baseline cost floor, tail reliability, and burst resilience. Paying Priority rates for overnight batch summaries wastes budget, while sizing Provisioned Throughput for rare traffic peaks turns idle reservations into sunk cost. This guide breaks down **four workload traffic patterns**, **five Google Cloud Gemini consumption options** (`Standard`, `Priority`, `Flex PayGo`, `Batch Inference`, and `Provisioned Throughput`), **GSU sizing and commitment rules**, and **spillover vs. hard-cap (`dedicated`) traffic routing**.

---

## What This Document Covers

1. **Matching Traffic Patterns to Serving Strategies:** Comparing **Steady & Critical**, **Bursty & Important**, **Tolerant & High Volume**, and **Flexible & Cost-Sensitive** workloads.
2. **The Four Pay-as-You-Go (PayGo) Tiers:** Price multipliers, internal availability SLOs (`99.5%`, `95%`, `80%`), latency guarantees, and Batch job best practices.
3. **Provisioned Throughput (PT) & GSU Sizing:** Estimating Generative AI Scale Units (`GSUs`), covering predictable baselines while spilling bursts to PayGo, commitment locks, and `Standard PayGo` spillover vs. `"dedicated"` header `429` caps.
4. **Bridging to `agents-cli` & Applying From Scratch:** Mapping interactive vs. batch workloads onto `agents-cli` evaluation/deployment patterns and testing capacity spillover offline.

---

## 1. Traffic Patterns and the Five Consumption Options

Before picking a billing tier, characterize the traffic pattern and latency tolerance of each path inside your agent:

| Traffic Pattern | Workload Characteristics | Example Use Cases | Best-Fit Consumption Option(s) |
| :--- | :--- | :--- | :--- |
| **Steady & Critical** | Consistent high QPS; requires low latency and high availability. | Real-time chatbots, live customer support (`Cymbal Support`), critical in-app generation. | **Provisioned Throughput** (for steady baseline) + **Standard / Priority PayGo** |
| **Bursty & Important** | Variable demand peaks; needs reliable bursts with moderate latency sensitivity. | Feature launches, marketing campaign spikes, event-driven summarizations. | **Standard PayGo** or **Priority PayGo** |
| **Tolerant & High Volume** | Large datasets, non-real-time (`O(hours)` turnaround acceptable); cost dominates. | Large-scale document summarization, product catalog enrichment, offline translation, data labeling. | **Batch Inference** (or **Flex PayGo**) |
| **Flexible & Cost-Sensitive** | Non-time-critical analysis tolerating delays/retries; lowest unit cost drives choice. | Daily log analysis, sentiment tracking, R&D model comparisons, internal drafting, bulk eval grading. | **Batch Inference** / **Flex PayGo** |

Google Cloud provides **five consumption options** across two purchasing paradigms: four **Pay-as-You-Go (PayGo)** per-token tiers with zero commitment, plus **Provisioned Throughput (PT)** capacity reservations.

```mermaid
flowchart TD
    Q["Classify Workload Path"] --> RT{"Requires Real-Time\nInteractive Response?"}
    RT -- "No (Async / Hours OK)" --> Big{"Large Backlog & Can\nUse Batch Job API?"}
    Big -- "Yes" --> Batch["Batch Inference\n(~50% off, 95% SLO, ~24h)"]
    Big -- "No (Keep Sync API)" --> Flex["Flex PayGo\n(~50% off, 80% SLO, best effort)"]
    RT -- "Yes" --> Steady{"High Predictable\nBaseline QPS?"}
    Steady -- "No (Variable / Bursty)" --> Pay["Standard (x1) or\nPriority (~x1.8, 99.5% SLO)"]
    Steady -- "Yes" --> PT["Provisioned Throughput (GSUs)\nfor Predictable Baseline"]
    PT --> Over{"Overage Policy When\nTraffic > Purchased GSUs?"}
    Over -- "Default (Protect Availability)" --> Spill["Spillover to Standard PayGo"]
    Over -- "dedicated Header (Hard Cap)" --> Cap["Hard Stop with HTTP 429"]
```

---

## 2. Pay-as-You-Go (PayGo) Consumption Tiers

With **PayGo**, you pay strictly per processed token with zero upfront term commitment. However, PayGo is not one flat rate—it offers **four service tiers** trading price multipliers against latency, priority, and availability guarantees *(always verify exact multipliers on the official Gemini platform pricing page)*:

| PayGo Tier | Typical Rate vs. Standard | Internal Availability SLO | Behavior & Best Practices |
| :--- | :--- | :--- | :--- |
| **Standard** | **×1** *(base reference)* | General shared pool | Default option for variable workloads without strict uptime SLAs; balances elastic scaling with standard per-token rates. |
| **Priority** | **~×1.8** *(around +80%)* | **99.5%** | Prioritizes qualified requests ahead of Standard PayGo inside the pool; built for critical, latency-sensitive production interactions. |
| **Flex PayGo** | **~×0.5** *(around −50%)* | **80%** | Keeps the standard API call shape while accepting best-effort execution—requests may delay or fail during demand spikes. Use for non-urgent jobs where occasional retries are acceptable. |
| **Batch Inference** | **~×0.5** *(around −50%)* | **95%** | Asynchronous job queue against a shared dynamic pool; results typically return within **~24 hours** with no predefined concurrency quotas (queues when saturated). Beats Flex on throughput and success rates for massive backlogs, though switching requires **batch API code changes**. |

### Batch Inference Operational Best Practices
- **Consolidate into fewer large jobs:** One large batch job achieves higher throughput than many tiny jobs.
- **Mind concurrency limits:** Keep concurrent batch jobs per project at **<= 48** (exceeding 48 concurrent jobs can queue jobs up to **72 hours**).
- **Schedule heavy backfills on weekends:** Shared batch pool throughput is typically higher over weekends.

*Cymbal Support example:* Live customer chat runs on **Standard** or **Priority** because a shopper is actively waiting for a reply, whereas Cymbal's nightly ticket-summarization job and bulk answer-quality re-evaluation shift cleanly to **Batch Inference** at roughly half the token rate.

---

## 3. Provisioned Throughput (PT)

**Provisioned Throughput (PT)** switches billing from variable per-token charges to **fixed reserved model capacity** over a committed term—billed regardless of whether your traffic consumes 100% or 10% of the allocation.

Capacity is measured in **Generative AI Scale Units (GSUs)** and modeled using the **Provisioned Throughput estimator** in the Google Cloud console. Conceptually, required capacity scales as:

```text
GSUs needed ≈ (input + output tokens per request) × requests per second ÷ throughput per GSU for the chosen model
```

*(Because throughput-per-GSU varies significantly by model and configuration, always read exact conversion rates from the console estimator.)*

### The Optimal Hybrid Pattern: Baseline on PT, Peaks on PayGo
Idle reserved GSUs represent **pure sunk waste**, so PT outperforms PayGo *only* when utilization stays high and consistent. Instead of provisioning PT for rare peak bursts, reserve GSUs to cover your **predictable steady baseline** and allow spiky surges to spill onto PayGo.

### Two Commitment & Routing Rules You Must Know
1. **Fixed, non-cancellable commitment terms:**
   Terms run from roughly **1 week** (for Google models, with no auto-renew) up to **1 year**. Capacity **increases** take effect immediately, whereas **decreases apply only at renewal**—so over-sizing a reservation locks in unused cost until term expiration.
2. **Spillover vs. Hard Budget Ceiling (`"dedicated"` header):**
   - **Default (Spillover enabled):** Once incoming traffic exceeds your reserved GSUs, overage automatically routes to **Standard PayGo** at per-token rates—protecting availability and customer UX (the right default for live **Cymbal Support** chat).
   - **Strict budget cap (`dedicated` header):** Passing the `"dedicated"` request header forces requests to remain strictly within reserved capacity and returns **HTTP `429`** errors once exhausted—enforcing a hard spending ceiling when budget caps matter more than serving every burst.

---

## 4. Bridging Consumption Options to `agents-cli` & ADK 2.0

Choosing the right serving tier reinforces key deployment and evaluation patterns in `agents-cli`:
- **Separating interactive serving from batch pipelines (`google-agents-cli-deploy` & `google-agents-cli-eval`):** Keep interactive user-facing ADK agents pointed at real-time endpoints (`Standard`, `Priority`, or baseline `PT` with spillover), while shifting large offline evaluations, synthetic dataset generation, and BigQuery bulk inference workflows onto **Batch** endpoints to capture the ~50% token discount.
- **Handling `429` limits cleanly in tool/runtime code (`google-agents-cli-adk-code`):** Whenever `"dedicated"` Provisioned Throughput caps are enabled to enforce budget ceilings, ensure your ADK agent and tool wrappers catch HTTP `429` responses gracefully—surfacing explainable fallback messages or HITL escalation (`Graceful failure`) instead of crashing sessions.

---

## 5. Applying These Principles From Scratch in Any New Project

Design traffic-aware consumption routing into any new agent codebase before provisioning production capacity:

1. **Classify Every Entry Point by SLA in SDD / Gherkin Specs:**
   - Tag each workflow explicitly in `Given / When / Then` specs as `Interactive-Critical` (`Priority` / `Standard` / `PT`), `Async-Batch` (`Batch`), or `Best-Effort` (`Flex`) so engineers never accidentally route background jobs through Priority pricing.
2. **Start on PayGo, Earn Provisioned Throughput With Measured Baselines:**
   - Launch on `Standard`/`Priority` PayGo while collecting multi-week production QPS and token-per-request distributions via observability traces; commit to `1-week` or longer GSU reservations only once steady baseline utilization justifies fixed spend.
3. **Explicitly Configure Overage Behavior (`Spillover` vs. `dedicated`):**
   - Document per environment whether over-quota traffic should protect uptime (default spillover to `Standard PayGo` for customer chat) or enforce hard budget caps (`dedicated` header + graceful `429` handling for internal sandboxes).
4. **Verify GSU Sizing, Spillover Math & `429` Fallbacks Offline:**
   - Write offline `unittest` checks validating GSU sizing formulas, hybrid `PT + PayGo spillover` cost calculators, batch job chunking/concurrency bounds (`<= 48` jobs), and graceful `429` fallback handling with zero live API calls.
