# Optimizing Cost of Model Usage

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Cost optimization strategies`)
> **Lesson:** 13 — Optimizing cost of model usage

## Purpose of This Document

Because model inference typically accounts for roughly half (or more) of a GenAI agent's monthly cloud bill, reducing token spend at the model layer produces immediate savings. Effective model-cost optimization attacks three separate dimensions simultaneously: **which tier** answers the request (**Model routing**), **how many expensive output and reasoning tokens** the model generates (**Strict output schemas + Thinking level calibration**), and **how cheaply repeated prompt prefixes are read** (**Static/dynamic context splitting for Caching**). This guide explains each technique cleanly and shows how combining them on **Cymbal Support** compounds input token savings up to **~95%**.

---

## What This Document Covers

1. **Model Routing Strategy (`Flash-Lite` / `Flash` vs. `Pro`):** Classifying requests by complexity, using confidence checks or ADK hierarchical routing, and guarding against misrouting regressions.
2. **Prompt Engineering for Strict Output & Thinking-Level Control:** Eliminating output bloat with `response_schema`, tuning `max_output_tokens` safely without truncation, and lowering Gemini 3.x thinking levels on deterministic lookups.
3. **Maximizing Context-Caching ROI:** Splitting static prefixes (`>= ~4,096` tokens) from dynamic per-turn state, comparing Explicit vs. Implicit modes, and compounding routing + caching up to **95% input cost reduction**.
4. **Bridging to `agents-cli` (`google-agents-cli-adk-code` & `google-agents-cli-eval`):** Implementing tiered `Workflow` routing with typed `output_schema` and validating cost cuts against `train`/`holdout` quality bars.
5. **Applying These Principles From Scratch in Any New Project:** Concrete workflow-routing, schema-bound, and offline verification practices.

---

## 1. Model Routing Strategy

Sending every query to `Gemini Pro` pays a large per-token premium even when 70–80% of real traffic consists of straightforward requests. **Model routing** classifies each incoming task and dispatches easy work to cheaper tiers (**`Flash-Lite`** or **`Flash`**), reserving **`Pro`** strictly for complex reasoning:

```mermaid
flowchart TD
    In["Incoming User Query\n(Dynamic Suffix)"] --> Pref["Prepend Cached Static Prefix\n(System Instructions + Policy Docs >= 4,096 tok)"]
    Pref --> Route["Fast Router / Classifier\n(Flash-Lite or ADK Workflow Node)"]
    Route -->|"Simple / Deterministic\n(Order lookup, shipping, FAQ)"| Cheap["Flash-Lite / Flash\nLow Thinking Level + Strict JSON Schema"]
    Cheap -->|"Low Confidence / Unsure"| Esc["Escalate to Pro"]
    Route -->|"Complex Troubleshooting\n(Multi-symptom policy reasoning)"| Esc
    Esc --> Pro["Pro Tier\nHigher Thinking Level + Strict Schema"]
```

You can implement routing either with a lightweight custom classifier (plus a confidence check that escalates to `Pro` whenever the cheaper tier is unsure) or natively through **Agent Development Kit (ADK)** dynamic routing and hierarchical orchestration.

- **Cymbal Support application:** Simple, high-volume queries (`"Where's my order?"`, shipping status, routine FAQs) stay on `Flash-Lite` / `Flash`, cutting inference spend dramatically while maintaining `Pro` quality for complex policy troubleshooting.
- **Misrouting risk to guard against:** Routing a complex dispute to `Flash` degrades answer quality—so always evaluate router + fallback escalation behavior on a representative eval dataset before rolling out tier splits.

---

## 2. Constraining Output Bloat and Calibrating Thinking Levels

Because **output tokens cost a steep multiple of input tokens** (`3x–6x`), cutting unnecessary generated tokens delivers far higher savings *per token* than trimming inputs. Two model settings control output generation directly:

### A. Controlled Generation (`response_schema` & `max_output_tokens`)
Enforcing a strict structured output shape prevents the model from emitting conversational preamble, apologies, or redundant summaries—while simplifying downstream parsing:

```python
# Example: constrain the model to a tight schema so it can't pad the output
generation_config = {
    "response_mime_type": "application/json",
    "response_schema": {"resolution": "string", "next_step": "string"},
    "max_output_tokens": 256,
}
```

Pair structured outputs with **stop sequences** where applicable, concise system instructions, and minimal few-shot examples.
> [!WARNING]
> **Size `max_output_tokens` for the hardest valid query:** Never set a token ceiling so low that legitimate complex troubleshooting replies truncate mid-JSON or drop essential steps.

### B. Calibrating Thinking Level (`Gemini 3.x`)
Reasoning-capable **Gemini 3.x** models generate internal reasoning (**thought**) tokens governed by configurable **thinking levels** (defaulting to dynamic **`high`** mode)—and **those internal thoughts bill at full output token rates**.

- Lower the thinking level (`thinking_limit` / thinking budget) for deterministic actions like **order lookups**.
- Reserve higher thinking levels strictly for **multi-symptom fault diagnosis** where extended planning materially improves accuracy.
- Because thinking calibration maps directly onto task difficulty, it pairs naturally with your **model router**.

---

## 3. Maximizing Context-Caching ROI

Context caching only saves money when static content is reused often enough to pay back write + storage costs. To capture maximum ROI:

1. **Place static context at the very start of the prompt:** Bundle everything identical across calls—system prompt, complex agent instructions, and stable policy documents (`Cymbal`'s return & warranty rules)—at the front (`>= ~4,096` tokens required for explicit caches on Gemini 3.x).
2. **Keep dynamic context strictly after the static prefix:** Place user queries, session-specific order histories, and fresh tool outputs at the end—never inject dynamic fields inside the cached header.
3. **Select Explicit vs. Implicit cleanly:**
   - **Explicit Caching (Developer-Managed):** Bills full input rate to write plus hourly per-token storage, guaranteeing a **~90% read discount** when hits recur frequently within the TTL (**1 hour default**; **unavailable on Flex or Batch tiers**).
   - **Implicit Caching (Automatic on Gemini 3.x):** Zero storage fee with automatic best-effort prefix discounts, though cache hits are not guaranteed.

**Compounding impact on Cymbal Support:** Caching the shared policy prefix (`~90%` read discount) *plus* routing intermediate steps to lighter model tiers compounds into **up to ~95% savings on input token costs**.

---

## 4. Bridging Model Optimization to `agents-cli` & ADK 2.0

Every lever in this lesson maps cleanly onto `agents-cli` (`google-agents-cli-adk-code` & `google-agents-cli-eval`):
- **ADK 2.0 `Workflow` routing (`adk-python-workflows.md`):** Build an `LlmAgent` classifier node with a Pydantic `output_schema` feeding conditional edges (`(classifier, fast_worker, "simple")`, `(classifier, pro_specialist, "complex")`) and `LlmAgent` schema constraints on downstream nodes—replacing bloated monolithic agents cleanly.
- **Validating reductions in `agents-cli` (`hillclimb.md`):** Test **model tier**, **thinking budget**, **instruction trimming**, and **prefix caching** across 3 fixed multi-turn `train` runs alongside `holdout` scores, promoting reductions only when quality remains inside baseline noise.

---

## 5. Applying These Principles From Scratch in Any New Project

Design model-layer cost efficiency directly into new agent codebases from initial scaffolding:

1. **Encode Routing & Escalation Contracts in SDD / Gherkin Specs:**
   - Define `Given / When / Then` routing scenarios specifying which task intents qualify for `Flash-Lite`/`Flash` + low thinking depth vs. when low confidence must escalate to `Pro` + higher thinking depth.
2. **Require Strict `output_schema` Definitions on All Structured Nodes:**
   - Back JSON outputs with Pydantic schemas sized realistically so schema enforcement strips prose padding without truncating valid multi-step reasoning.
3. **Enforce Static-Prefix / Dynamic-Suffix Prompt Builders:**
   - Build prompts through a deterministic formatter placing immutable instructions and policy docs first (`>= 4,096` tokens when explicitly caching) and per-request history/data last, never embedding timestamps or request IDs inside the prefix.
4. **Verify Routing, Schema Bounds & Prefix Splits Offline With `unittest`:**
   - Write offline `unittest` suites testing router branch selection, fallback escalation on low-confidence mock flags, prefix immutability across simulated turns, and output-schema serialization before running live LLM evaluations.
