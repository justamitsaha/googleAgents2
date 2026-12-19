# Module: Foundations of GenAI Unit Economics

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Foundations of GenAI unit economics`)
> **Lesson:** 2 — Module: Foundations of GenAI unit economics

## Purpose of This Document

Estimating the cost of a generative AI or agentic application differs fundamentally from sizing a traditional cloud workload. Rather than paying for steady compute instances or fixed storage allocations, a single user interaction with an agent can fan out across multiple distinct billable cloud services—generating variable **input**, **cached**, and **output** token volumes across multi-step reasoning turns. Because published GenAI prices and model tiers evolve rapidly, memorizing point-in-time dollar figures goes stale almost immediately. This guide introduces the **mental framework and vocabulary** needed to understand *how* Google Cloud meters AI products so your cost reasoning stays accurate even as models and rate cards change.

---

## What This Document Covers

1. **Why GenAI Costs Differ From Traditional Cloud Bills:** How a single multi-step reply (illustrated by the **Cymbal Support** agent) triggers multiple simultaneously metered products.
2. **Why Metering Mechanics Outlast List Prices:** Focusing on billing dimensions rather than point-in-time screenshots, plus mandatory verification against official **Gemini platform pricing** and the **Google Cloud Pricing Calculator**.
3. **Three Pillars of GenAI Unit Economics:** Previewing the **Four AI Metering Categories**, the **Token Economy** (`Input`, `Cached`, `Output`), and **Consumption Options** (`Pay-as-You-Go` vs. `Provisioned Throughput`).
4. **Bridging to `agents-cli` (`google-agents-cli-eval` & Observability):** Keeping token/call metering decoupled from dollar estimates in evaluation and telemetry workflows.
5. **Applying These Principles From Scratch in Any New Project:** Practical steps to inventory billable components, parameterize regional pricing configs, and test unit-economics formulas offline.

---

## 1. Why GenAI Unit Economics Behave Differently

In classic cloud architectures, cost scales predictably with infrastructure primitives you provision upfront (CPU cores, RAM, disk capacity, or static request counts). In generative and agentic systems, cost scales dynamically with **runtime cognition and orchestration**:

- **Multi-product fan-out per turn:** One user message sent to an agent such as the course's running **Cymbal Support** example rarely executes a single isolated API call. A single reply may combine model inference calls, tool invocations, retrieval/search lookups, and runtime orchestration—touching several billable Google Cloud products simultaneously.
- **Variable payload lengths:** Reasoning depth, conversation history growth, retrieved context size, and tool output verbosity vary dynamically from query to query.

```mermaid
flowchart TD
    User["User Query -> Cymbal Support Agent"] --> Multi["Single Agent Reply Touches\nMultiple Billable Cloud Products"]
    Multi --> M1["Pillar 1: Metering Category\n(Which of the 4 AI metering\nmodels applies to each product?)"]
    Multi --> M2["Pillar 2: Token Economy\n(Input, Cached & Output tokens\n+ rate-driving dimensions)"]
    Multi --> M3["Pillar 3: Consumption Option\n(Pay-as-You-Go vs.\nProvisioned Throughput)"]
    M1 --> Est["Unit Cost Model\n(Verify Current Rates by Region\n& Config via Official Pricing Tools)"]
    M2 --> Est
    M3 --> Est
```

### Metered Mechanics vs. Memorized Prices
Because providers update model capabilities, introduce new tiers, and adjust pricing across regions and configurations frequently, **memorizing exact dollar-per-token rates is brittle**. What endures across model generations is understanding **how each product meters usage** and **which architectural dimensions move those meters**.

---

## 2. Three Learning Pillars of Module 1

Building an accurate cost model for any agentic solution rests on three foundational skills developed across this module:

| Foundation Pillar | Core Question Answered | Why It Matters Architecturally |
| :--- | :--- | :--- |
| **1. Four Categories of AI Metering** | *How does Google Cloud meter and bill each AI product an agent relies on?* | Prevents blind spots when an agent stitches together foundation models, grounding/search, vector retrieval, and managed runtimes that use different billing units. |
| **2. The Token Economy (`Input`, `Cached`, `Output`)** | *What happens inside a model call, and which configuration choices shift the per-token rate?* | Separates cheap cached prefix reads from full input prefill and higher-priced output generation—highlighting where prompt bloat or thinking depth multiplies spend. |
| **3. Consumption Options (`Pay-as-You-Go` vs. `Provisioned Throughput`)** | *How should you purchase capacity for a given workload profile?* | Matches elastic bursty workloads to on-demand pay-per-use billing while reserving predictable, latency/queue-sensitive enterprise traffic via dedicated throughput. |

---

## 3. Running Example & Pricing Governance Note

Throughout this course, architectural and estimation principles anchor on one consistent scenario: the **Cymbal Support** agent—showing concretely how customer support turns map onto real Google Cloud AI billing lines rather than abstract math alone.

> [!IMPORTANT]
> **Point-in-Time Pricing Governance:** Any dollar amounts shown in course examples, walkthroughs, or Pricing Calculator screenshots are strictly **illustrative snapshots**. Google Cloud GenAI pricing changes frequently and varies significantly by **region** and **deployment configuration**. Before finalizing budgets or architectural trade-offs, always look up current applicable prices on the official **Gemini platform pricing page** and the **Google Cloud Pricing Calculator**.

---

## 4. Bridging Unit Economics to `agents-cli` (`google-agents-cli-eval` & Observability)

This separation between **stable metered quantities** and **volatile rate cards** matches how `agents-cli` approaches token and cost measurement (`google-agents-cli-eval/references/hillclimb.md`, *Measure tokens and latency*):

- **Measure raw metered quantities first:** During evaluation, sum `prompt`, `output`, `thinking`, and `cached` token counts across every model call (including multi-turn follow-ups where context caching and compaction take effect) across 3 fixed `train` runs before and after any change.
- **Label calculated spend strictly as estimates:** Because rate cards vary by tier, region, and billing agreement, multiply observed token counts by list prices **only as explicitly labeled estimates**—and validate actual billed consumption in deployed dev/production dashboards (`google-agents-cli-observability`).

---

## 5. Applying These Principles From Scratch in Any New Project

Establish durable unit-economics discipline on day one of a new agent project—before memorizing a single price table:

1. **Maintain a Component Metering Inventory (Architecture BOM):**
   - List every external dependency your agent touches (model calls, embeddings/RAG retrieval, grounding tools, managed runtime, code execution) alongside *how* each is metered (tokens, queries, compute seconds) before sizing traffic.
2. **Capture Metering Budgets in SDD / Gherkin Specs:**
   - Express cost expectations in terms of **bounded metered units** (`input_tokens`, `cached_tokens`, `output_tokens`, `tool_calls_per_turn`) rather than hardcoded currency constants that rot whenever list pricing changes.
3. **Externalize Regional Rate Cards From Code:**
   - Store currency-per-unit conversion factors in configurable rate-card files/configs annotated with region, tier, and effective date—pointing back to official Gemini platform pricing and the Google Cloud Pricing Calculator for refresh audits.
4. **Verify Cost Estimators deterministically Offline:**
   - Write offline `unittest` cases validating your token-summation and multi-product BOM calculation formulas across single-turn and multi-turn mock traces (checking cached-token discounts and region config selection) without making live cloud or LLM calls.
