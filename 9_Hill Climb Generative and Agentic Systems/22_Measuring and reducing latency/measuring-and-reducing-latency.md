# Measuring and Reducing Latency

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Managing latency and cost`)
> **Lesson:** 22 — Measuring and reducing latency

## Purpose of This Document

Output quality, latency, and cost constantly pull in opposite directions: pushing flagship models to maximum reasoning depth produces top accuracy while making every response slow and expensive. If teams ignore latency until quality hill climbing is finished, they risk building an accurate agent that fails production responsiveness SLAs. This guide explains **how** to measure latency honestly (**percentiles** over averages, separating **TTFT** from **TTLT**), **which seven system-wide levers** actually cut response time safely, and **why provisioned throughput solves concurrency/queueing rather than single-request speed**.

---

## What This Document Covers

1. **Latency Measurement & Expectations:** Setting latency targets upfront, tracking tail behavior via **percentiles (`p99`)**, and distinguishing **Time To First Token (`TTFT`)** from **Time To Last Token (`TTLT`)**.
2. **Seven Latency Improvement Levers:** UX streaming, model tiers, thinking-depth vs. output-length parameters, caching, concise prompting, workflow redesign, and late-stage PEFT.
3. **Throughput vs. Latency (Provisioned Throughput):** Why adding capacity lanes reduces queuing delays under heavy load without making an individual unqueued request faster.
4. **Bridging to `agents-cli` (`google-agents-cli-eval` & Observability):** Isolating warm latency from CLI startup overhead and validating latency wins against baseline variance.
5. **Applying These Principles From Scratch in Any New Project:** Practical steps to define latency SLAs in specs, instrument percentile telemetry, and test warm/concise contracts early.

---

## 1. Latency Measurements and Expectations

You cannot simultaneously maximize output quality, minimize latency, and minimize inference cost. Larger models running higher thinking budgets generate more internal thought tokens and take significantly longer on every request.

**Align on latency expectations before Round 1**, and track latency continuously throughout development—never wait until weeks of quality tuning are finished only to discover the system violates real-world response limits.

### Measure Percentiles, Not Averages
Arithmetic averages hide severe slowdowns inside long-tail traffic. Always measure latency distributions using **percentiles**—especially **`p99`** (the slowest 1% of requests), where tail hiccups hit real users hardest.

### Separate `TTFT` From `TTLT`

```mermaid
flowchart LR
    Req["Request Sent"] --> Q["Queue Wait\n(Reduced by Provisioned Throughput\nONLY when congested)"]
    Q --> Prefill["Model Prefill & First Thought/Token"]
    Prefill -->|"TTFT: Time To First Token\n(Perceived responsiveness;\nimproved by streaming & prefix caching)"| Stream["Streaming / Multi-Step Execution"]
    Stream -->|"TTLT: Time To Last Token\n(Total completion time;\nwhen user has the full answer)"| Done["Complete Response Ready"]
```

- **TTFT (Time To First Token):** How quickly the user sees the system start responding. Stakeholders often focus heavily here because streaming creates an immediate sense of responsiveness.
- **TTLT (Time To Last Token):** Total elapsed time until the complete answer finishes arriving.

**`TTFT` and `TTLT` do not always move together:** enabling streaming dramatically shrinks `TTFT` while leaving `TTLT` completely unchanged. Always monitor both—users cannot act on incomplete critical data until `TTLT` completes.

---

## 2. Seven Levers to Reduce Latency

Effective latency hill climbing attacks bottlenecks across the entire stack rather than focusing solely on the model:

| Lever Category | Concrete Interventions | Key Nuance / Trade-Off |
| :--- | :--- | :--- |
| **1. UX and interface** | Enable **streaming** and **progressive disclosure** in user-facing apps. | Improves perceived **`TTFT`** dramatically with zero quality loss, even though `TTLT` remains unchanged. |
| **2. Model size** | Step down model tiers where quality targets still hold (for example, Gemini **Flash-Lite** is faster than **Flash**, which is faster than **Pro**). | Biggest raw speed lever; test carefully across both `train` and `holdout` so quality stays inside acceptable bounds. |
| **3. Generation parameters** | Reduce **thinking/reasoning depth** first; cap maximum output length only carefully. | **Lower thinking budget before capping output tokens**: a hard output cap can truncate answers mid-thought and unpredictably destroy quality. |
| **4. Caching** | Reuse stable prefixes (system instructions, static docs) and monitor **cache hit ratio**. | Higher prefix cache hits cut prefill computation and speed up `TTFT`. |
| **5. Prompt engineering** | Instruct concise answers, trim bloated few-shot examples, and adopt token-efficient tool formats. | Fewer generated tokens reduce `TTLT` proportionally; concise inputs speed prefill. |
| **6. Rearchitecting workflows** | **Fuse sequential steps**, **parallelize independent subtasks**, and route simple subtasks to smaller/faster models. | Cuts round-trip network and serial LLM waits; verify fused steps don't overload reasoning. |
| **7. PEFT (LoRA)** | Fine-tune narrow repetitive behaviors into adapter weights to strip instructions and few-shots at runtime. | Complex and slow to maintain—keep strictly as a late-stage optimization after outer levers saturate. |

---

## 3. Throughput vs. Latency (Why Provisioned Throughput Isn't a Speed Hack)

A frequent architectural misconception is buying **provisioned throughput** expecting individual model calls to finish faster. It does not speed up unqueued execution.

> **Mental model:** Think of a highway—**latency is the length of the trip**, while **throughput is the number of lanes**. Adding lanes lets more cars travel concurrently without making the trip shorter for an individual car traveling on an open road.

Under heavy concurrency, incoming requests wait in a **queue** until model compute becomes available. What **provisioned throughput** buys is dedicated, consistent capacity that reduces or eliminates queueing and dropped requests when demand exceeds shared capacity:

| Queue State Before Provisioned Throughput | Effect on Perceived Latency After Activating It |
| :--- | :--- |
| **Heavy queue** (requests waiting across the board) | Perceived average latency drops noticeably because queue wait disappears. |
| **Very short / bursty queue** | Only tail percentiles (**`p99+`**) see lower perceived latency. |
| **Empty queue** | **Zero** latency improvement on individual requests. |

Use provisioned throughput to guarantee consistent concurrency and prevent queue-induced `p99` spikes—not to accelerate an already unqueued single turn.

---

## 4. Bridging Latency Optimization to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` cost/latency guidance (`google-agents-cli-eval/references/hillclimb.md`) operationalizes clean measurement and quality-preserving speedups:

- **Subtracting startup overhead from latency runs:** Because no single eval summary reports tokens or latency automatically per case—and local CLI invocations can fold framework startup time into timings—measure warm latency across **3 fixed `train` runs** against an already-running agent (or against a dev deployment via `google-agents-cli-observability`), or subtract a measured startup baseline so framework bootstrap doesn't skew comparisons.
- **Quality-protected keep/revert criterion:** Keep a latency optimization *only* if latency improves beyond its own run-to-run noise **and** both `train` and `holdout` quality scores stay within baseline noise.
- **Coordinated framework-neutral levers:** Combine stepping down model tier or thinking budget with trimming dead/redundant instructions, returning only used fields from tools, keeping tool sets minimal, stabilizing prefixes for caching, and merging back-to-back tool calls to cut total turns (`TTLT`).

---

## 5. Applying These Principles From Scratch in Any New Project

Bake disciplined latency observability and targets into any new agent repository from day one:

1. **Lock `TTFT`, `TTLT`, and `p99` Budgets Alongside Quality in Specs (SDD & Gherkin):**
   - Include explicit latency thresholds (`p95`/`p99` `TTFT` and `TTLT`) inside early acceptance specs (`Given / When / Then`) so quality climbing never silently outgrows production responsiveness requirements.
2. **Instrument Breakdown Spans Early (`Queue + TTFT + Tool/Sub-Step + TTLT`):**
   - Emit OpenTelemetry spans separating queue wait, prefill (`TTFT`), tool execution, and full completion (`TTLT`) so you immediately know whether to parallelize workflows, shrink payloads, or add provisioned throughput.
3. **Prioritize Streaming + Thinking-Budget Dials Before Output Truncation:**
   - Enable response streaming first for user-facing apps, tune reasoning depth down for routine steps, and avoid blunt `max_output_tokens` caps unless outputs have predictable deterministic length bounds.
4. **Verify Warm Timing & Compact Payloads Offline/Locally First:**
   - Keep tool output trimming, schema compaction, and concise formatting verified with offline `unittest` assertions (`len`, field allowlists) and benchmark warm 3-run `train` latency before rolling changes out to production.
