# Model Pricing by Tier and Capability

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Building blocks of cost estimation`)
> **Lesson:** 7 — Model pricing by tier and capability

## Purpose of This Document

Sending every request in an agent system to a flagship model "just to be safe" is the fastest way to blow past unit-economics budgets—especially when multi-turn history, lengthy retrieved PDFs, multimodal attachments, and endpoint settings interact silently on every call. This guide explains **how Gemini model tiers (`Pro`, `Flash`, `Flash-Lite`), input/output modalities, PayGo service tiers, global vs. regional endpoints, and the `~200K` context-length threshold combine to determine the token cost of a call**, using the **Cymbal Support** agent to match quality requirements to the lowest viable cost tier.

---

## What This Document Covers

1. **Model Tiers (`Pro`, `Flash`, `Flash-Lite`) & Task Routing:** Choosing the lowest tier proven by evaluation to meet quality targets—and checking **Model Garden** cards before locking capabilities.
2. **Usage-Based Pricing by Modality:** Distinguishing per-token multimodal inputs (`Flash` audio surcharge vs. `Pro` parity) from **per-image** and **per-second (`Veo`)** generation billing.
3. **PayGo Service Tiers & Endpoint Location Scope:** Treating `Standard`, `Priority`, `Flex/Batch`, and `global` vs. single-region endpoints as explicit call-time design levers.
4. **The `~200K` Context-Length Pricing Cliff:** Why crossing ~200K input tokens on `Gemini Pro 3.x` roughly doubles rates across *both* input and output—and how tight context hygiene avoids silent cost spikes.
5. **Bridging to `agents-cli` & Applying From Scratch:** Routing workloads across `Workflow` tiers in ADK 2.0, evaluating tier shifts safely, and verifying threshold rules offline.

---

## 1. The Model Tier: `Pro`, `Flash`, and `Flash-Lite`

Within the **Gemini 3.x** family, tiers trade reasoning depth against per-token price:

| Model Tier | Capability Profile | Relative Cost | Ideal Agentic Workload |
| :--- | :--- | :--- | :--- |
| **`Pro`** | Top reasoning capability for nuanced multi-step synthesis. | Highest *(several times `Flash` rate)* | Complex policy troubleshooting, delicate planning, or ambiguous reasoning where lighter tiers fail evaluation. |
| **`Flash`** | Balanced mid-tier capability and speed. | Mid-range *(baseline default)* | Strong default for the majority of production agent turns and general tool orchestration. |
| **`Flash-Lite`** | Built for high-volume, latency-sensitive simple tasks. | Lowest | Classification, routing, extraction, and simple structured lookups (`"where's my order?"`). |

**The single largest model-cost lever** is picking the lowest model tier that passes your data-driven evaluation quality bar.

### Avoid One-Model Agents (`Cymbal Support` Example)
Production agents handle wildly uneven request complexity. Routing a high-volume `"where's my order?"` lookup to `Pro` wastes budget—**`Flash`** or **`Flash-Lite`** handles it accurately and faster. Reserve **`Pro`** for complex multi-step troubleshooting over dense policy documents, letting a routing layer direct each intent to the right tier (explored further in Module 3).

> [!TIP]
> **Verify Model Cards in Model Garden:** Before locking a model choice, inspect its card in **Model Garden** on the Gemini platform to verify exact supported input/output data types (audio, images, video, text, PDF), token limits (e.g., `1M` input / `64K` output on Gemini 3.5 Flash), supported features (context caching, batch prediction, Provisioned Throughput), and links to current pricing.

---

## 2. Usage-Based Pricing by Modality

Across standard text calls, **output tokens always cost a multiple of input tokens**—meaning trimming response verbosity and excess thinking delivers outsized token savings compared to small input trims.

Once an agent handles **non-text media**, modality changes *either* the rate *or* the billing unit entirely:

| Modality | Billing Unit | Rate Behavior | Example in `Cymbal Support` |
| :--- | :--- | :--- | :--- |
| **Audio & image inputs** | **Per token** *(encoded media tokens)* | **`Flash`-class** applies a higher rate to **audio** input than text/image/video; **`Pro`-class** prices all input modalities identically. | Customer attaches a photo of a damaged item -> billed as input tokens at the model's image rate. |
| **Image generation** | **Per image** | Rate rises with output image **resolution**. | Future feature generating product/troubleshooting visuals shifts out of per-token billing to per-image billing. |
| **Video generation (`Veo`)** | **Per second** of generated video | Billed by video duration generated rather than tokens. | Generating a short how-to clip meters strictly per second of video output. |

Always inventory **every modality** inside a mixed-modality workflow and label its billing unit explicitly—adding image or video generation introduces completely different unit economics than text chat.

---

## 3. PayGo Consumption Options and Endpoint Location Scope

Two call-time configuration choices directly scale your per-token rate *(confirm current multipliers on the Gemini platform pricing page)*:

1. **PayGo Service Tier Multiplier:**
   - **`Standard` (`1×` base):** Default choice for interactive workloads without strict latency premiums (e.g., **Cymbal Support** live customer chat).
   - **`Priority` (`~1.8×`, around `+80%`):** Higher-priority queuing and latency protection for mission-critical interactive traffic.
   - **`Flex` / `Batch` (`~0.5×`, around `-50%`):** Discounted tier for asynchronous jobs without human wait loops (e.g., Cymbal's overnight ticket summarization job).
2. **Endpoint Location Scope (`global` vs. single region):**
   Routing inference calls to a **`global` endpoint** can carry a slightly lower rate than pinning a specific single region whenever data-residency and compliance requirements allow it. Because both service tier and endpoint are API-call parameters, they remain flexible architectural switches rather than fixed model properties.

---

## 4. The Context-Length Threshold (`~200K` Cliff on `Pro`)

One critical pricing mechanic stays invisible in small prototypes and strikes suddenly in production: on **Gemini Pro 3.x** models, crossing approximately **200K input tokens** shifts the **entire request—both *all* input tokens and *all* high-cost output tokens—into a higher pricing tier roughly `2×` the base rate** *(always check current thresholds and multipliers on the official pricing page)*.

```mermaid
flowchart TD
    Req["Incoming Agent Turn"] --> Ctx{"Input Tokens on Pro 3.x\n>= ~200K Threshold?"}
    Ctx -- "No (< ~200K)" --> Base["Base Tier Rate\n(1x Tier Rate for Input & Output)"]
    Ctx -- "Yes (>= ~200K)" --> High["Elevated Tier Rate (~2x)\nApplies to ALL Input AND Output Tokens!"]
    High -. "Fix via Tight Context Control" .-> Slim["Retrieve Fewer Relevant Chunks\n+ Proactively Trim History"]
    Slim --> Ctx
```

### Why Agents Cross `200K` Silently
A single Cymbal Support troubleshooting turn combining a long warranty PDF, multi-turn history, and rich tool definitions can cross **200K tokens** without any single artifact looking extreme—doubling per-token costs on that turn's expensive output tokens too. Keep context lean through targeted retrieval (fewer, higher-relevance chunks) and proactive history trimming.

---

## 5. Bridging to `agents-cli` & ADK 2.0

These pricing mechanics map directly onto **ADK 2.0 `Workflow` routing** and **`agents-cli` evaluation** (`google-agents-cli-adk-code` & `google-agents-cli-eval`):

- **Tiered routing inside ADK 2.0 `Workflow` graphs:** Use a fast, inexpensive `Flash-Lite` / `Flash` classifier node (`LlmAgent(model=..., output_schema=...)`) to route routine lookups straight to lightweight workers, escalating via conditional graph edges (`(classifier, pro_specialist, "complex")`) only when complex policy reasoning is genuinely needed.
- **Validating tier downgrades empirically (`hillclimb.md`):** Step down from `Pro` to `Flash` (or `Flash` to `Flash-Lite`) as an isolated hill-climbing round—promoting the cheaper tier only if `train` and `holdout` quality remain inside baseline noise across multi-run verification.
- **Watching context growth across multi-turn tests:** Track prompt token counts across follow-up turns in the same session so silent context accumulation never pushes production `Pro` traffic over the `~200K` boundary.

---

## 6. Applying These Principles From Scratch in Any New Project

Embed tier discipline, modality clarity, and context-cliff protection into a new agent codebase early:

1. **Tag Every Use Case With Tier & Modality in SDD / Gherkin Specs:**
   - Capture explicit routing rules (`Given a simple status query -> Route to Flash-Lite; Given multi-policy dispute -> Route to Pro`) and list every non-text billing unit (`tokens`, `images`, `video_seconds`) in initial specs before wiring endpoints.
2. **Enforce Context Budgets Well Below Threshold Cliffs:**
   - Add programmatic token-budget guards and automatic history/RAG trimming well below `Pro`'s `~200K` inflection point so no turn crosses into `2×` pricing silently.
3. **Separate Interactive Endpoints From Batch Workers by Config:**
   - Keep `service_tier` (`Standard` / `Priority` vs. `Batch`) and `endpoint` (`global` vs. regional) configurable per pipeline stage rather than hardcoded globally.
4. **Verify Tier, Modality & `200K` Step-Up Calculators Offline:**
   - Build deterministic `unittest` tests covering multi-tier routing cost rollups, mixed-modality unit billing (`per token`, `per image`, `per second`), and `Pro` step-up threshold behavior before running live API workloads.
