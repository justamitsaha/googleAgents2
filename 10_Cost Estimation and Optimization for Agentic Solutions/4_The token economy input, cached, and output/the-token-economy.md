# The Token Economy: Input, Cached, and Output

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Foundations of GenAI unit economics`)
> **Lesson:** 4 — The token economy: input, cached, and output

## Purpose of This Document

On most generative AI and agentic bills, **token-based model calls** make up the largest cost line. Yet teams frequently mispredict spend by treating all tokens as equal, ignoring hidden thinking tokens, overlooking non-linear context-length price jumps, or assuming caching is always cheaper than standard input reads. This guide breaks every Gemini model call into its three billed quantities (**input**, **cached input**, and **output** tokens), explains the **five dimensions** that alter per-token rates, and gives you durable **structural ratios** for architectural cost decisions—while predicting Cymbal Support token drivers before a single request runs.

---

## What This Document Covers

1. **Three Token Buckets Inside Every Call:** **Input tokens** (including tool definitions), **Cached input tokens** (**Implicit** vs. **Explicit** caching economics), and **Output tokens** (**Response** vs. **Thought** tokens).
2. **Unit Cost vs. Volume Drivers Across Token Types:** Comparing `Regular Input`, `Implicit Cached`, `Explicit Cached`, `Response Output`, and `Thought Output`.
3. **Five Dimensions That Shift the Per-Token Rate:** **Model tier**, **Context-length threshold (`~200K`)**, **Input modality**, **Service tier**, and **Endpoint routing (`global` vs. regional)**.
4. **Durable Structural Ratios:** Pro vs. Flash, Output over Input (`3x–6x`), Cached vs. Standard (`~90%` discount on reads), Batch vs. Standard (`~50%`), and Flash Audio vs. Text.
5. **Bridging to `agents-cli` (`google-agents-cli-eval`) & Applying From Scratch:** Multi-turn token accounting, cache-prefix stability, and offline token-model unit verification.

---

## 1. Input, Cached Input, and Output Tokens

A **token** is the fundamental unit processed by a Large Language Model—roughly a short word or a few characters of text, or the corresponding encoded chunk of an image, audio clip, or video segment. Token-based billing divides every model call into **three billed quantities**, each priced per million tokens:

```mermaid
flowchart LR
    subgraph In["Inputs Sent to Model (Every Turn)"]
        Sys["System Prompt + Tool Definitions\n(Reusable Static Prefix -> Cacheable!)"]
        Dyn["User Message + Retrieved Context +\nConversation History (Dynamic Suffix)"]
    end
    Sys -->|"Implicit (Auto) or Explicit Cache Hit\n(~90% read discount)"| Model["Gemini Model Call"]
    Dyn -->|"Regular Input Rate"| Model
    Model --> Th["Thought Output Tokens\n(Internal reasoning — billed as Output!)"]
    Model --> Out["Response Output Tokens\n(Visible reply or Tool Calls — 3x–6x Input rate)"]
```

### A. Input Tokens
**Input tokens** cover *everything* transmitted to the model on that call:
- The **user's current message**
- **System instructions / prompts**
- **Retrieved context** (Vector Search chunks, grounding data, documents)
- **Conversation history** accumulated across earlier turns
- **Tool definitions** (the function names, descriptions, and schemas injected into every turn)

*Cymbal Support example:* Even a short `"Where's my order?"` customer message producing a two-sentence answer still carries heavy **input tokens** because every turn includes Cymbal's system prompt, the customer's order history, and all tool definitions—making **context size control** one of the highest-leverage cost controls.

### B. Cached Input Tokens (`Implicit` vs. `Explicit`)
Caching stores repeated input prefixes so the model skips reprocessing them from scratch on subsequent calls:

| Caching Mode | Who Manages It? | Cost & Behavior Mechanics | Best Fit |
| :--- | :--- | :--- | :--- |
| **Implicit caching** | Automatic (enabled by default on **Gemini 3.x**) | **Zero storage fee.** Grants an automatic discount whenever the runtime detects a repeated prefix (**cache hit**). Hits are **non-deterministic** (and can be disabled if strict deterministic input processing is required). | Opportunistic savings on stable system prompts, static tool lists, and multi-turn histories with zero code/storage overhead. |
| **Explicit caching** | Developer-managed | Developer explicitly declares cached content and references it in prompts. **Discounts are guaranteed**, *but* writing to the cache bills at the **full input rate** and holding it incurs a **per-token-hour storage fee**. | Large, heavily reused static artifacts (long policy corpora/codebases) where `initial write + TTL storage + discounted reads < standard uncached reads`. |

### C. Output Tokens (`Response` vs. `Thought`)
**Output tokens** cover everything the model generates back and divide into two subcategories:
- **Response output tokens:** Visible final text or structured tool-call payloads returned to the user or downstream callers.
- **Thought output tokens:** Internal reasoning tokens generated by reasoning/thinking models prior to emitting the response. Whether thoughts are shown to users, logged for monitoring, or completely hidden, **thought tokens always bill at the full output token rate**.

### Summary Profile Across Token Types

| Token Type | Relative Unit Cost | Typical Volume Behavior |
| :--- | :--- | :--- |
| **(Regular) Input tokens** | **Cheap** | Highly variable—scales with input length, modality, retrieved context, history, and system instructions. |
| **Implicit cached tokens** | **Cheapest** | Variable—depends directly on prefix **cache hit rate**. |
| **Explicit cached tokens** | **Cheaper** *(plus storage fee)* | Fixed/predictable—determined by developer cache configuration and TTL. |
| **Response output tokens** | **High** | Variable and non-deterministic—driven by user query, prompt instructions, and verbosity. |
| **Thought output tokens** | **High** | Variable and non-deterministic—driven directly by **thinking level** settings. |

---

## 2. Five Dimensions That Change the Per-Token Price

Even within the same model family, two seemingly similar API calls can bill at noticeably different rates across five pricing dimensions:

| Dimension | How It Affects the Rate | Agent Architecture Implication |
| :--- | :--- | :--- |
| **1. Model tier** | Higher capability tiers charge higher per-token rates: **Pro > Flash > Flash-Lite** (in Gemini 3.x). | Selecting the smallest tier meeting your quality bar is usually the largest single cost reduction available. |
| **2. Context-length threshold** | On **Pro-class models**, crossing a large input threshold (**around 200K tokens**) steps up the rate for the **entire request—both input and output tokens**. | An agent accumulating policy docs, RAG chunks, history, and tool definitions can silently cross ~200K tokens and spike the whole turn's bill. |
| **3. Input modality** | **Pro-class models** charge the same across text, image, video, and audio inputs; **Flash-class models bill audio input higher** than text/image/video. | Multimodal requests (e.g., a Cymbal customer uploading a photo of damaged goods) bill at that modality's token mapping. |
| **4. Service tier** | Same model call billed at **Standard**, **Priority** (premium for latency-sensitive traffic), or **Flex / Batch** (discounted rate for asynchronous high-volume jobs). | Route offline summarization, synthetic eval generation, and overnight bulk processing to **Flex (Batch)**. |
| **5. Endpoint** | Using a **global endpoint** can carry a slightly lower per-token rate than pinning a single specific region. | Where data-residency constraints permit, evaluate global endpoints to reduce baseline token pricing. |

---

## 3. Why We Reason With Durable Structural Ratios

Because exact dollar rate cards change frequently while the structural economics of a metering category move slowly, architectural design uses **durable ratios**—verifying exact figures on the official **Gemini platform pricing page** only right before quoting or committing budgets:

| Ratio Dimension | Durable Pattern | Practical Design Takeaway |
| :--- | :--- | :--- |
| **Model Tier (`Pro` vs. `Flash`/`Flash-Lite`)** | Pro models typically cost **2x–4x** smaller Flash / Flash-Lite models (and Flash-Lite sits lower still). | Reserve Pro for tasks that fail quality checks on Flash; route classification, extraction, and simple support lookups to Flash/Flash-Lite. |
| **Output over Input** | Output tokens typically cost **3x–6x** input tokens. | Trimming verbose generated prose and tightening excessive thinking levels saves several times more *per token* than trimming input tokens. |
| **Cached vs. Standard Input** | Reading cached input costs roughly **1/10th** of standard input (**~90% discount**), while writing to the cache costs the full standard input rate. | Keep reusable instructions, tool schemas, and policy docs at the very front of the prompt as an immutable prefix. |
| **Batch vs. Standard** | **Flex (Batch)** execution typically costs **~50% (half)** of the Standard tier rate. | Move non-real-time back-office jobs, catalog indexing, and offline batch grading onto Batch. |
| **Audio vs. Text (Flash-class)** | On Flash-class models, audio input costs a **multiple** of text input. | Avoid sending unnecessary raw audio where concise text transcripts suffice unless acoustic nuance is required. |

---

## 4. Bridging Token Economics to `agents-cli` (`google-agents-cli-eval` & ADK 2.0)

The `agents-cli` cost methodology (`google-agents-cli-eval/references/hillclimb.md`) translates these exact mechanics into daily workflow checks:

- **Sum all four token counters across multi-turn sessions:** Measure `prompt`, `output`, `thinking`, and `cached` tokens summed across every call inside a session—explicitly testing **follow-up turns in the same session**, because implicit caching and context compaction only materialize over multi-turn exchanges.
- **Prefix stability preserves the ~90% cache discount:** Avoid mutating system instructions, prepending timestamps/IDs, or swapping tool definitions dynamically mid-conversation—mutating early tokens invalidates your prefix cache and converts cheap `cached` tokens back into full-price `input` tokens.
- **Control `output` + `thinking` (`3x–6x` multiplier) alongside `Tool output size`:** Lowering thinking budget on simple steps and returning compact tool payloads keeps multi-turn context safely below Pro's **~200K context-length threshold** while shrinking both input and high-cost output bills.

---

## 5. Applying These Principles From Scratch in Any New Project

Structure prompts, tool schemas, and specs around token economics from the first commit:

1. **Order Prompts Strictly Static-First, Dynamic-Last:**
   - Place immutable system instructions, tool schemas, and shared reference docs at the start of every request, putting per-user state, retrieved RAG chunks, and the latest turn at the end so **implicit/explicit prefix caching** hits automatically.
2. **Add Context-Threshold & Output-Ratio Guards to SDD / Gherkin Specs:**
   - Write behavioral specs (`Given / When / Then`) establishing soft alarms well below Pro's **~200K threshold** (e.g., triggering context compaction or RAG pruning before hitting step-up pricing) and bounding thinking budgets and verbose output formats.
3. **Separate Real-Time (`Standard`/`Priority`) vs. Offline (`Flex/Batch`) Paths:**
   - Tag background jobs (catalog enrichment, batch evals, nightly summaries) cleanly in architecture specs so they use asynchronous Batch endpoints (~50% lower rate) rather than interactive endpoints.
4. **Verify Breakeven Math & Context Step-Ups Offline With `unittest`:**
   - Write offline Python `unittest` unit checks against your project's token estimator verifying:
     - Correct separation of `input`, `cached`, `response_output`, and `thought_output` tokens,
     - Explicit-cache breakeven (`write + TTL storage + hits < uncached reads`), and
     - Whole-request step-up pricing when simulated multi-turn input crosses the `~200K` context threshold—without calling any live APIs.
