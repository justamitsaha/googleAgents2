# Pricing Agentic Solution Components on GEAP / Gemini Platform

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Building blocks of cost estimation`)
> **Lesson:** 9 — Pricing agentic solution components on GEAP *(Gemini platform)*

## Purpose of This Document

Foundation-model tokens are rarely the *only* line item on an agentic cloud bill. Hosting the agent runtime, executing generated code in sandboxes, persisting conversation sessions and long-term memories, running continuous vector indexes, embedding documents, and grounding answers against live web search each introduce **distinct billing units**—while "free" function calling quietly expands token consumption and stored session events. This guide maps every surrounding component of a production agent onto its true meter so you can tag every line item accurately before building a full end-to-end estimate.

---

## What This Document Covers

1. **Agent Runtime & Platform Subscriptions:** Active compute/sandbox (`vCPU-hour` + `GiB-hour`), event-based **Sessions**, volume-based **Memory Bank**, and **Seat-based** platform licenses.
2. **RAG & Retrieval Metering:** **Text & Multimodal Embeddings**, continuous **Vector Search** serving nodes, and managed **Agent Retrieval** (`Index Serving` + `Payload Database`).
3. **Grounding & Function Calling Economics:** Why **Grounding with Google Search** bills per search query on top of tokens, whereas **Function calling** carries no feature surcharge yet silently scales token and session-event volume.
4. **Bridging to `agents-cli` (`google-agents-cli-deploy` & `google-agents-cli-adk-code`):** Designing runtime efficiency, session hygiene, and lean tool definitions in ADK 2.0.
5. **Applying These Principles From Scratch in Any New Project:** Inventorying non-model agent meters in specs and verifying multi-component BOM math offline.

---

## 1. Agent Runtime and Platform Subscriptions

Even before adding RAG retrieval or web grounding, running a deployed agent already spans **three distinct billing families** outside model inference and tool tokens:

```mermaid
flowchart TD
    Agent["Deployed Agent Architecture"] --> Model["Model Inference\n(Token-Based / PT GSUs)"]
    Agent --> Runtime["Agent Runtime Layer"]
    Agent --> Platform["Platform Supervision\n(Seat-Based: Monthly / Licensed User)"]

    Runtime --> C["Runtime Compute & Code Sandbox\n(Resource-Based: vCPU-hr + GiB-hr\nto nearest second)"]
    Runtime --> S["Sessions\n(Per 1,000 content events stored:\nmsgs, replies, tool calls & results)"]
    Runtime --> M["Memory Bank\n(Per 1,000 stored/mo +\nper 1,000 retrieved)"]
```

| Component | Metering Unit | Cost Behavior & Hidden Watch-Out |
| :--- | :--- | :--- |
| **Runtime compute** | **`vCPU-hour` and `GiB-hour`** measured to the nearest second for active execution *(monthly free tier available)*. | Scales with **active wall-clock time**, not token volume—agents that finish fast and release resources promptly keep compute bills low, whereas idle waiting holds compute open. |
| **Code execution** | **`vCPU` and `GiB` rates** for the isolated sandbox environment running agent-generated code. | Same resource-based active execution dynamics as Runtime compute. |
| **Sessions** | Per **1,000 content events stored** *(user requests, model responses, function calls, and tool results)*. | **Chatty / tool-heavy agents warning:** Because every turn and tool round-trip logs multiple content events, session storage can exceed raw runtime compute cost. |
| **Memory Bank** | Per **1,000 memories stored per month** + per **1,000 memories returned** *(free tier on retrieval)*. | Scales with long-term memory accumulation and cross-turn recall frequency. |
| **Platform user licenses (GEAP / Gemini platform)** | **Seat-based** fixed monthly subscription per licensed human user. | Independent of individual prompt usage (for example, human support staff managing escalations for **Cymbal Support**). |

*(Always confirm current unit rates and free-tier thresholds on the Agent Runtime pricing page before finalizing quotes.)*

---

## 2. Retrieval and Grounding Components

In a **Retrieval-Augmented Generation (RAG)** agent, external data grounding touches multiple meters across ingestion, continuous serving, and query execution:

### A. Retrieval Stack Components

| Retrieval Component | Billable Unit | Key Architectural Takeaway |
| :--- | :--- | :--- |
| **Text embeddings generation** | Per **1,000 characters** *(standard text-embedding models)* or per **1M tokens** *(newer Gemini embedding models)*. | Scales with corpus ingestion volume and live query embedding frequency. |
| **Multimodal embeddings generation** | Per **image** or per **second of audio/video**. | Separate non-text ingestion pipelines explicitly when pricing mixed media catalogs. |
| **Vector Search** | **Resource-based:** Continuous **per-node-hour serving cost** + index build & storage fees. | Serving nodes stay online continuously for availability, accruing node-hour costs **even during low query traffic**. |
| **Agent Retrieval tool** *(Managed)* | Unified engine billed across **Index Serving** *(provisioned compute for Approximate Nearest Neighbor / ANN search)* + **Payload Database** *(storage & vector/document operations)*. | Consolidates vector indexing and payload lookup under two clear managed cost lines. |

### B. Grounding and Function Calling

| Capability | Separate Feature Fee? | True Cost Drivers |
| :--- | :--- | :--- |
| **Grounding with Google Search** | **Yes** — billed **per search query** *(priced per 1,000 grounding requests)*. | Stacks **on top of** standard model token charges whenever live web search supplements parametric or Vector Search context. |
| **Function calling (Tools)** | **No** — zero dedicated tool-invocation fee. | Generates cost strictly through **standard input/output tokens** (every tool definition injected on every turn + emitted call args + returned results) **and** extra **Session content events** stored per tool call/result. |

This is why "free" function calling still demands **D.U.M.B.** discipline: verbose tool schemas and bloated JSON payloads silently expand both token bills and Session event counts on every single turn.

---

## 3. Bridging Solution Components to `agents-cli` & ADK 2.0

Every component above maps directly onto `agents-cli` lifecycle workflows:
- **Runtime & session sizing (`google-agents-cli-deploy`):** Deploying ADK apps to **Agent Runtime** exposes compute/memory sizing and session backends—making fast step execution, bounded retries (`Workflow` `timeout` / `RetryConfig`), and prompt resource release directly measurable in runtime bills.
- **Cutting tool & session amplification (`google-agents-cli-adk-code` & `google-agents-cli-eval`):** Pruning unused tools (`Tool count`), trimming returned tool JSON payloads (`Tool output size`), and merging back-to-back tool calls (`Fewer turns and tool calls` in `hillclimb.md`) simultaneously shrink **model tokens**, **Agent Runtime active seconds**, and **Session content events stored**.

---

## 4. Applying These Principles From Scratch in Any New Project

Account for non-model infrastructure meters early when architecting any new agent solution:

1. **Maintain a Full-Stack Component Meter List Alongside Your Architecture Diagram:**
   - Track all seven potential meters explicitly—*Model tokens*, *Runtime `vCPU`/`GiB`-seconds*, *Code Sandbox seconds*, *Session content events*, *Memory Bank writes/reads*, *Embeddings + Vector/Retrieval serving*, *Google Search grounding queries*, and *Operator seats*—so non-token lines never get overlooked.
2. **Design Lean Event & Payload Hygiene in SDD / Gherkin Specs:**
   - Specify maximum turn/retry loops and trimmed tool-return schemas in `Given / When / Then` specs so chatty trajectories do not inflate both token counts and per-1,000-event Session charges.
3. **Justify `Always-On` Retrieval Compute Against Expected QPS:**
   - Evaluate continuous **Vector Search** node-hour baselines against managed **Agent Retrieval** or on-demand alternatives early, avoiding oversized idle serving clusters during low-traffic pilots.
4. **Verify Multi-Component Cost Calculators Offline With `unittest`:**
   - Build deterministic `unittest` checks summing token costs, active runtime `vCPU`/`GiB` seconds, session events (`turns * events_per_turn`), Memory Bank tiers (respecting free retrieval allowance), continuous Vector Search node-hours, and grounding query counts from synthetic trace profiles before running live deployments.
