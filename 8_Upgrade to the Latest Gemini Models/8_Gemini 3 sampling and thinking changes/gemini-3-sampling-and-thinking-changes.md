# Gemini 3 Sampling and Thinking Changes

## Purpose of This Document

Upgrading application code to Gemini 3+ is not just swapping a model string—**Gemini 3 fundamentally changes sampling defaults (`temperature=1.0`), replaces numeric thinking token budgets with categorical `thinking_level` controls, and enforces encrypted `thought_signature` state tokens across Function Calling loops**, while **Gemini 3.5 Flash** introduces default **thought preservation** across turns. Keeping legacy Gemini 2.5 settings (such as `temperature=0.0`, `thinking_budget`, or hand-stripped JSON response parts) can cause looping issues, degraded reasoning, or HTTP `400` errors. This guide explains *why* each behavior changed and what code updates ensure smooth migrations.

## What This Document Covers

1. **Sampling Parameter Changes (`temperature`, `top_p`, `top_k`):** Why Gemini 3 optimizes for `temperature=1.0`, when custom values cause loops, and using schemas instead of low temperature.
2. **`thinking_level` vs. Legacy `thinking_budget`:** Configuring `"minimal"`, `"low"`, `"medium"`, and `"high"`, avoiding dual-field API errors, and SFT `"minimal"` requirements.
3. **Thought Signatures (`thought_signature`) in Tool & Multi-Turn Loops:** Parallel vs. sequential signature rules, automatic SDK handling vs. raw JSON `400` errors.
4. **Thought Preservation in Gemini 3.5 Flash:** Default reasoning continuity across turns, consistency rules, and token/latency tradeoffs.
5. **Knowledge Cutoff & Native SDK Migration:** January 2025 cutoff awareness and migrating off compatibility shims.
6. **Applying These Principles From Scratch in Any New Project:** Practical checklist for Gemini 3+ client and agent wrappers.

---

## 1. Sampling Parameters: Why `temperature=0.0` Hurts Gemini 3

With Gemini 2.5 and earlier models, developers routinely set `temperature=0.0` to squeeze out deterministic, factual, well-formatted responses. **In Gemini 3, lowering temperature is strongly discouraged:**

- **Optimized defaults:** Gemini 3's reasoning engine is tuned specifically for **`temperature = 1.0`** and **`top_p = 0.95`**, with **`top_k` fixed at `64`**.
- **Risk of overriding defaults:** Although the Gemini 3 API still accepts custom `temperature` and `top_p` values, departing from defaults can **degrade performance or trigger repetition/looping bugs**.
- **How to enforce structured format instead:** Rather than lowering `temperature`, use **`response_mime_type`** paired with explicit **schema constraints** to guarantee strict structured outputs.

---

## 2. Migrating From `thinking_budget` to `thinking_level`

Gemini 3 replaces legacy numeric thinking token budgets (`thinking_budget`) with categorical reasoning levels (`thinking_level`):

| Setting Dimension | Gemini 2.5 & Earlier *(Legacy)* | Gemini 3 & Later *(Current)* |
| :--- | :--- | :--- |
| **Control parameter** | Numeric `thinking_budget` (token count). Scheduled for deprecation/removal. | Categorical **`thinking_level`**: `"minimal"`, `"low"`, `"medium"`, or `"high"` *(check the model card for each model's default)*. |
| **Conflict rule** | Legacy only. | **Never pass both `thinking_level` and `thinking_budget`** in the same config object—doing so triggers an **API error**. |
| **SFT training rule** | Standard tuning config. | During **Supervised Fine-Tuning (SFT)** on Gemini 3, set **`thinking_level="minimal"`** (disable thinking). |

```python
# Configure thinking level using the Google Gen AI SDK
config = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(
        thinking_level=types.ThinkingLevel.LOW
    )
)
```

Experiment across `"minimal"`, `"low"`, `"medium"`, and `"high"` against your baseline evaluation suite to pick the lowest thinking tier that hits your accuracy bar within latency and cost targets.

---

## 3. Thought Signatures (`thought_signature`) Across Multi-Turn & Tool Calls

When a thinking model issues an external tool call, it pauses internal reasoning. **Thought signatures** are encrypted state tokens returned in the model's response so Gemini can resume its exact chain of thought once you feed the function result back.

```mermaid
flowchart TB
    Turn1["User Request -> Gemini 3 Model"] --> Think["Internal Reasoning Pauses\nfor Tool Execution"]
    Think --> SigRules{"Where Signature Lives\nin Response"}
    SigRules -->|"Parallel Function Calls"| First["1st Function Call Part\nCarries thought_signature"]
    SigRules -->|"Sequential Multi-Step Calls"| Each["EACH Function Call Part\nCarries thought_signature"]
    SigRules -->|"No Function Call"| Last["Last Response Part\nCarries thought_signature"]

    First & Each & Last --> SendBack{"How History Is Returned"}
    SendBack -->|"Google Gen AI SDK Chat /\nAppend Full Response Object"| Auto["Handled Automatically"]
    SendBack -->|"Raw JSON Requests /\nStripped Part"| Err["400 Error:\nContent block missing thought_signature"]
```

### Handling Rules
- **Using the Google Gen AI SDK cleanly:** Relying on standard SDK chat history helpers—or appending the full unmodified model response object back into `contents`—forwards `thought_signature` tokens automatically with no manual plumbing.
- **Constructing raw JSON payloads manually:** Gemini 3 Pro validates signatures strictly. You **must echo every `thought_signature` back on the exact part where it was received**; omitting it returns a **`400` error** (`missing a thought_signature`).

---

## 4. Thought Preservation in Gemini 3.5 Flash

**Gemini 3.5 Flash** preserves intermediate reasoning thoughts across conversation turns **by default**, rather than stripping prior thoughts before sending history back to the model:

- **Where it helps:** Improves continuity and success rates on complex multi-step workflows such as **iterative debugging** and **code refactoring**—with zero API code changes required.
- **Consistency invariant:** Always provide either the **complete turn context** *(thoughts + function calls + tool responses)* or omit prior context cleanly; feeding partial, half-stripped turns degrades quality.
- **Token & latency awareness:** Preserving thoughts grows conversation input size over long threads. For short, independent single queries, clearing prior thoughts between turns avoids unnecessary token cost and latency.

---

## 5. Knowledge Cutoff & API Modernization

- **Knowledge cutoff:** Gemini 3 carries an internal training knowledge cutoff of **January 2025**—use grounding, retrieval, or tools for events and SDKs released afterward.
- **Refactor to the native API library:** Although temporary backward-compatibility layers exist on Google Cloud, migrate agent wrappers onto the native Gemini 3 SDK (`google-genai`) so full thinking, structured-output, and signature support work reliably long term.

---

## 6. Applying These Principles From Scratch in Any New Project

When adopting Gemini 3+ in any new or upgraded agent codebase:

1. **Remove Legacy Sampling Overrides:** Delete hardcoded `temperature=0.0` settings; keep defaults (`temperature=1.0`, `top_p=0.95`) and enforce JSON/formatting strictly via `response_mime_type` and schemas.
2. **Switch Cleanly to `thinking_level`:** Strip all deprecated `thinking_budget` fields globally so dual-parameter conflicts can never fire at runtime, and set `thinking_level="minimal"` for SFT jobs.
3. **Never Strip Raw Response Parts Between Tool Turns:** Append full SDK response `Content` objects to conversation history so `thought_signature` tokens round-trip intact on every parallel and sequential tool call.
4. **Control Multi-Turn Thought Growth Intentionally:** Keep full thought history enabled for deep multi-step debugging/coding flows in Gemini 3.5 Flash, while clearing history on independent single-shot turns to control tokens and latency.
5. **Re-Benchmark `thinking_level` Tiers Against Held-Out Evals:** Test `"minimal"`, `"low"`, `"medium"`, and `"high"` against your baseline quality, latency, and token metrics before promoting production configs.
