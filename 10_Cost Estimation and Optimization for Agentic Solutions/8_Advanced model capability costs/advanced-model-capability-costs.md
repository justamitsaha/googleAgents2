# Advanced Model Capability Costs

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Building blocks of cost estimation`)
> **Lesson:** 8 — Advanced model capability costs

## Purpose of This Document

Context caching is one of the highest-impact cost levers in agentic systems, cutting repeated input token charges by roughly 90%. However, **explicit context caching is not free**: it charges full input price to populate the cache plus continuous hourly storage fees—and it is unavailable on Flex PayGo and Batch Inference tiers. Without verifying the **break-even condition** and eligibility rules, teams either enable caching on low-traffic endpoints where storage silently increases the bill, or double-count Batch and caching discounts in spreadsheets. This guide explains the **three-part billing structure**, **Gemini 3.x eligibility constraints**, **break-even logic**, and how to evaluate caching cleanly in **Cymbal Support**.

---

## What This Document Covers

1. **Three-Part Context Caching Metering:** Cache write rate (`100%`), discounted cache reads (`~10%`), and hourly storage charges (`per million tokens per hour`).
2. **Gemini 3.x Eligibility & Exclusion Rules:** `~4,096` token minimum, `1-minute` minimum / `1-hour` default TTL, and incompatibility with **Flex PayGo** and **Batch Inference**.
3. **Break-Even Economics (`When Caching Pays Off`):** Comparing reuse frequency per TTL window against idle storage overhead—and applying the logic to **Cymbal Support**.
4. **Bridging to `agents-cli` (`google-agents-cli-eval`) & Applying From Scratch:** Measuring multi-turn cache hit ratios and validating break-even math offline.

---

## 1. Context Caching: Three-Part Billing Structure

Context caching lets Gemini reuse a large static input block across subsequent model calls instead of reprocessing those tokens from scratch each time. Remember that caching exists in two operational modes:
- **Implicit caching:** Automatic and enabled by default on **Gemini 3.x** with **zero storage fee**, yielding opportunistic savings on repeated prefixes—though cache hits are not guaranteed.
- **Explicit caching:** Developer-managed cache declarations giving **guaranteed read discounts**, governed by a **three-part billing structure**:

| Billing Component | Rate Behavior | Economic Role |
| :--- | :--- | :--- |
| **1. Writing content to the cache** | Billed at the **full standard input token rate** *(no discount on ingestion)*. | Upfront fixed investment per cache creation / refresh. |
| **2. Reading cache on subsequent calls** | Billed at the steeply discounted cached input rate (**~10%** of standard input rate -> **~90% discount**). | Generates cumulative savings on every hit. |
| **3. Storage overhead** | Continuous fee billed **per million tokens per hour** while the cache stays active. | Ongoing clock-time cost that erodes savings during idle periods. |

---

## 2. Gemini 3.x Eligibility Rules & Service-Tier Exclusions

Before assuming an agent prompt can leverage explicit caching, validate three technical constraints on **Gemini 3.x**:

1. **Minimum cacheable block size (~4,096 tokens):** Short system prompts or brief snippets fall below the minimum threshold and cannot be cached explicitly.
2. **Configurable Time-to-Live (TTL):** Explicit caches default to a **1-hour TTL** (with a **1-minute minimum**), matching storage duration to expected traffic density.
3. **Not available on `Flex PayGo` or `Batch Inference`:** Context caching applies to Standard / Priority PayGo paths and **cannot be combined with Flex PayGo or Batch Inference**.

```mermaid
flowchart TD
    Block["Candidate Static Prompt Block"] --> Size{"Size >= ~4,096 Tokens\n(Gemini 3.x)?"}
    Size -- "No" --> NoSize["Ineligible for Explicit Cache\n(Standard Input or Keep Lean)"]
    Size -- "Yes" --> Tier{"Runs on Flex PayGo\nor Batch Inference?"}
    Tier -- "Yes" --> NoTier["Caching Unavailable\n(Use Batch ~0.5x Only — Do NOT Double-Count!)"]
    Tier -- "No (Standard / Priority)" --> Reuse{"Read > ~2–3 Times\nPer TTL Window?"}
    Reuse -- "No (Low Traffic / Idle)" --> Idle["Storage Overhead + Write\nCan Exceed Standard Input Cost"]
    Reuse -- "Yes (High Reuse)" --> Win["Cache Pays Off\n(~90% Read Savings Recoup Write + Storage)"]
```

### Applying Eligibility to `Cymbal Support`
- **Qualifies (`Clear Win`):** Cymbal Support's **static system prompt combined with its return-and-warranty policy documents** easily exceeds ~4,096 tokens and stays identical on every interactive customer turn.
- **Does Not Qualify:** Short one-off snippets (too small) and Cymbal's **nightly Batch ticket summarization job** (Batch Inference excludes caching—do not stack `~0.5×` Batch pricing and `~90%` cache savings together in your cost model).

---

## 3. Break-Even Logic: When Caching Pays Off

Because cache writes bill at `100%` of standard input price and hourly storage ticks continuously, **explicit caching only reduces total spend once read savings exceed `write cost + storage cost`**:

- **Without storage overhead:** Writing once at `1.0×` and saving `~0.9×` per cached read recovers the write cost after **roughly the second read**.
- **With hourly storage overhead:** Long idle intervals between requests accumulate storage charges while generating zero read savings, pushing break-even further out.
- **Directional engineering rule:** A large, static block read **more than a couple of times per TTL window** typically saves money; a rarely triggered feature or single-use prompt quietly loses money under explicit caching.

For this reason, when modeling real agent costs, **cache hit rate** (and average reads per TTL window) is a primary driver determining whether explicit caching saves budget or silently inflates the invoice.

---

## 4. Bridging Context Caching to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` optimization workflow (`google-agents-cli-eval/references/hillclimb.md`) aligns closely with cache economics:
- **Test caching on multi-turn sessions:** Implicit/explicit cache hits only show up when evaluating **follow-up turns inside the same session** (`Caching and compaction only show on multi-turn sessions`), so include multi-turn traces across 3 fixed `train` runs when benchmarking cache impact.
- **Freeze prefixes early:** Place static system instructions, policy docs, and fixed tool definitions ahead of dynamic user messages/history so prefix cache hits stay high (`~90%` discount) rather than invalidating the prefix on every turn.

---

## 5. Applying These Principles From Scratch in Any New Project

Adopt these rules before enabling explicit caching or modeling cache discounts in a new project:

1. **Separate Static Reusable Context From Dynamic Per-Turn State:**
   - Architect prompts cleanly into a `>= 4,096`-token immutable prefix (policies, schemas, guidelines) plus a dynamic suffix so both implicit and explicit caching work without churn.
2. **Capture Break-Even & Exclusion Rules in SDD / Gherkin Specs:**
   - Express caching policies in `Given / When / Then` specs covering traffic thresholds (*"Only maintain an explicit cache when QPS per TTL exceeds break-even"*), TTL sizing, and tier exclusions (*"Batch jobs must not claim cache discounts"*).
3. **Never Double-Count `Batch` and `Caching` in Cost Spreadsheets:**
   - Model `Batch (~0.5×)` and `PayGo + Context Caching` as mutually exclusive paths per workload.
4. **Verify Cache Break-Even Math Offline With `unittest`:**
   - Write offline `unittest` tests validating explicit cache break-even formulas (`write + TTL_hours * storage_rate + hits * cached_rate` vs. `total_calls * standard_rate`), minimum `4,096`-token thresholds, and Batch-tier exclusion flags before provisioning caches in production.
