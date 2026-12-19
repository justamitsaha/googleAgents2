# Managing Frameworks, Context, and State

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Hill climbing within agent frameworks`)
> **Lesson:** 14 — Managing frameworks, context, and state

## Purpose of This Document

Agent frameworks do heavy lifting behind the scenes—tracking conversation threads, calling tools, compacting long histories, and loading persistent memories. During hill climbing, however, invisible framework automation is a prime source of false conclusions: an edit to a tool or prompt can silently push token counts over a compaction threshold or read stale external state, making an improvement look like a regression. This guide explains how to bring **context management**, **external state**, **custom summarization/memory**, and **Retrieval-Augmented Generation (RAG)** under explicit observability and control.

---

## What This Document Covers

1. **Frameworks as Part of the System Under Test:** Why hidden framework behavior skews experiments unless logged and actively controlled.
2. **Compaction, Memory Management, and External State:** How framework subtractions and injections trigger confusing side effects, and why deterministic external state resets are mandatory.
3. **Manual Context Control:** Tuning thresholds plus using **Custom summarization prompts** and **Active, developer-controlled memory**.
4. **Hill Climbing RAG Pipelines:** Diagnosing the four RAG failure modes and iterating one lever at a time across **Search parameters**, **Reranking**, **Query rewriting**, and **Response structure**.
5. **Bridging to `agents-cli` & ADK 2.0:** Avoiding shared-user state leakage in `eval generate` and measuring multi-turn caching/compaction properly.
6. **Applying These Principles From Scratch in Any New Project:** Practical steps to instrument context diffs, mock external state, and write deterministic offline state/RAG tests.

---

## 1. Agent Frameworks and Context Visibility

An **agent framework** acts as the runtime orchestrator: it maintains conversation history, drives the tool-calling loop, persists state, and streams responses to users. While those abstractions remove boilerplate, the framework's most consequential job during hill climbing is **context management**—deciding *exact tokens the model actually receives on every call*.

**Core rule:** **Treat the framework as part of the system under test, not an invisible black box.** If your framework silently drops older turns or injects background memory differently between runs (or differently in staging versus production), experiments measure framework side effects rather than your actual change.

---

## 2. Context Management Abstractions and External State

Framework context management revolves around two complementary mechanisms—one subtractive and one additive:

| Abstraction | Direction | What It Does Before Model Calls | Hill Climbing Risk |
| :--- | :--- | :--- | :--- |
| **Compaction** | **Out** of history | Summarizes or truncates (windows) older messages when conversation length crosses a token threshold. | Can silently discard crucial constraints, IDs, or earlier tool findings mid-trajectory. |
| **Memory management** | **Into** history | Persists variables or retrieved memories across turns/sessions and injects them into upcoming turns. | Can smuggle stale context or unintended hints across unrelated test cases. |

### The Hidden Compaction Trap (Why Unlogged Context Confuses RCA)
Consider what happens when a seemingly positive improvement makes quality drop:

```mermaid
flowchart LR
    A["1. Tool Returns Longer Output\n(More descriptive output schema)"] --> B["2. Context Crosses Threshold\n(Total tokens exceed window limit)"]
    B --> C["3. Side Effects in Trajectory\n(Compaction silently strips early details)"]
    C --> D["4. Quality Drop\n(Agent loses needed reasoning facts)"]
    D --> E["5. False Conclusion\n(Team blames the new tool schema instead of compaction)"]
```

Without logging **when** compaction or memory retrieval triggers—and recording the **exact pruned prompt** handed to the model—you blame the new tool schema and revert a genuinely better design. Worse, if test environments summarize or truncate differently than production, production failures become impossible to reproduce offline.

### External State Must Reset Between Runs
Agents also mutate state *outside* the model's context window: local filesystems, databases, and remote APIs. If run 2 reads a record modified by run 1, evaluation metrics are no longer comparable. For reproducible hill climbing, **reset or emulate external systems** so every run begins from the exact same baseline state.

---

## 3. Manually Controlling Context for Demanding Systems

Do not leave compaction thresholds, history buffers, or summarizer prompts on opaque framework defaults—they are hill-climbing levers in their own right. For high-stakes or long-horizon agents, two manual techniques outperform generic automation:

1. **Custom Summarization Prompt:**
   Generic chat summarizers paraphrase dialogue loosely and discard technical precision. Write domain-specific summarization instructions requiring the compactor to retain **critical identifiers**, **approaches/paths that have already failed** (so the agent does not loop), and **active schemas or constraints**.
2. **Active, Developer-Controlled Memory:**
   Maintain explicit structured state outside automatic history pruning—such as a dedicated `MEMORY.md` artifact or explicit framework-managed state variables (like ADK `session.state`)—so you retain full control over what stays durable across long tasks and never lose key facts to compaction.

---

## 4. Hill Climbing Retrieval-Augmented Generation (RAG)

**RAG** dynamically fetches supporting documents at query time and places them into context. Because retrieved text defines what the model can reason over, broken retrieval breaks even top-tier foundation models.

### Four Common RAG Failure Modes
- **Low retrieval recall:** Search misses the chunks containing the actual answer, leaving the model blind.
- **Context window pollution:** Too many or overly verbose chunks flood the context and distract reasoning.
- **Lost-in-the-middle:** Relevant evidence sits buried in the middle of a long retrieved block and gets overlooked.
- **Out-of-date vector index:** Stale, un-synced, or duplicate records return obsolete or redundant passages.

### Four RAG Tuning Levers (One Change Per Round)

```mermaid
flowchart LR
    Q["User Query"] --> QR["1. Query Rewriting\n(Rephrase / decompose into search terms)"]
    QR --> Ret["2. Retrieve Top-K\n(Tune chunk size, overlap, fixed or dynamic K)"]
    Ret --> RR["3. Rerank\n(Reorder chunks by relevance)"]
    RR --> RS["4. Structure Context\n(Numbered XML tags / markdown headers)"]
    RS --> LLM["Model Reasoning -> Grounded Answer"]
```

| Lever | What You Tune | Key Trade-Off |
| :--- | :--- | :--- |
| **1. Search parameters** | **Chunk size**, **chunk overlap**, and retrieved count **`K`** (or adaptive `K` scaled by query/chunk similarity). | Raising `K` improves recall but raises latency/tokens and increases context pollution. |
| **2. Reranking** | Insert a **reranker** that re-scores and reorders fetched candidates by relevance before sending to the model. | A strong reranker frequently outperforms blindly increasing `K`. |
| **3. Query rewriting** | Have a model rewrite or decompose the raw user query into targeted search terms prior to retrieval. | Consistently beats raw `query -> chunk` embedding similarity alone. |
| **4. Response structure** | Wrap returned chunks in clear structural delimiters such as **numbered XML tags** or **markdown headers**. | Reduces boundary confusion and mitigates *lost-in-the-middle* slips. |

Treat each RAG change as a controlled single-variable experiment, tracking **retrieval recall** alongside **final answer quality** so improvements are unambiguous.

---

## 5. Bridging Framework & State Hygiene to `agents-cli` & ADK 2.0

The `agents-cli` evaluation workflow (`google-agents-cli-eval/references/hillclimb.md`) aligns directly with these context and state safeguards:
- **Guarding against leftover state in `eval generate`:** `agents-cli eval generate` runs all cases in a dataset under a single user ID. Watch trajectories carefully for **session state, persistent memory, or workspace files** created by earlier cases that either contaminate later cases or leak answers across runs.
- **Measuring multi-turn caching and compaction realistically:** Prefix caching and context compaction only become visible over **multi-turn sessions**, so evaluate tokens (including cached tokens) and latency on follow-up turns within the same session rather than single-turn smoke tests alone.
- **ADK 2.0 explicit state boundaries:** Use deterministic `Workflow` stages and structured `RequestInput` / session state fields to keep critical workflow data separate from conversational message compaction.

---

## 6. Applying These Principles From Scratch in Any New Project

Build transparent context and state boundaries before writing complex agent loops:

1. **Log Exact Model Inputs and Context Events From Day One:**
   - Emit structured logs whenever compaction triggers, memory injects variables, or RAG chunks enter the prompt, alongside the exact rendered context size.
2. **Isolate & Reset External State Deterministically:**
   - Use ephemeral sandboxes, clean temporary directories, or deterministic mock state fixtures reset before every evaluation case so no run inherits side effects from prior runs.
3. **Define Retrieval & Compaction Contracts in Specs (SDD & Gherkin):**
   - Write `Given / When / Then` scenarios specifying what state/identifiers *must* survive long-turn compaction (`Active, developer-controlled memory` + `Custom summarization prompt`) and minimum retrieval recall targets before tuning prompts.
4. **Verify Context Builders and State Fixtures Offline First:**
   - Unit-test chunking/delimiter formatting (numbered XML or markdown boundaries), custom state persistence, and external reset hooks offline via `unittest`/`pytest` before running live LLM evaluations across `train` and `holdout` splits.
