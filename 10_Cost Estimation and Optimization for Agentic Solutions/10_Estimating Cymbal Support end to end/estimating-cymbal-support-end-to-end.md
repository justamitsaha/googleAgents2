# Estimating Cymbal Support End to End

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Building blocks of cost estimation`)
> **Lesson:** 10 — Estimating Cymbal Support end to end

## Purpose of This Document

Knowing how individual AI services are metered means little until you can turn a real workload description into a **defensible monthly cost estimate** and stress-test which levers actually move the bill. Using the **Cymbal Support** customer-service agent as a complete worked architecture, this guide walks from a dozen transparent workload assumptions to a full **fixed-plus-variable monthly line-item budget**, a **cost per successful conversation**, targeted **sensitivity stress tests**, and a **first-pass purchasing strategy** across Standard PayGo, Flex/Batch, Priority, and Provisioned Throughput.

> [!IMPORTANT]
> **Point-in-Time Rate Card Notice:** Every dollar rate and calculation below uses **June 2026** illustrative list prices for teaching structure. Always verify live regional rates on the official Gemini platform pricing page before quoting production budgets.

---

## What This Document Covers

1. **Sorting Meters Into Fixed vs. Per-Query Buckets:** Separating capacity floors from variable unit economics—and understanding where second-granular Runtime sits in between.
2. **From 12 Workload Assumptions to a Full Monthly Line-Item Budget:** Computing tokens, explicit caching, runtime, state (Sessions & Memory Bank), retrieval, grounding, evaluation, and seats end to end (`\$14,820/month` or `~15¢` per conversation all-in).
3. **Reading the Cost Mix Honestly:** Why model tokens represent only ~50% of the bill, why explicit caching saves `>\$20,000/month`, and why the infrastructure long tail matters.
4. **The Six-Step Estimation Recipe & Sensitivity Stress Testing:** Rebuilding the estimate for any agent and testing non-linear levers (`thinking` tokens, volume scaling, grounding rate, cache loss).
5. **Choosing How to Pay & Bridging to `agents-cli`:** Deciding when Standard PayGo, Batch (`~50% off`), Priority, or Provisioned Throughput (`17 GSUs = \$34,000/mo`) fit—plus automating offline BOM checks.

---

## 1. Cost Structure: Fixed vs. Per-Query (and Where Runtime Sits)

Before doing any arithmetic, partition every billable component into two distinct behavioral buckets:

| Cost Bucket | Components in Cymbal Support | How It Behaves as Adoption Grows | Strategic Question Answered |
| :--- | :--- | :--- | :--- |
| **Fixed costs** | **200 Gemini seats** (`\$6,000`), **Vector Search nodes**, **explicit cache storage** while kept warm, any **Provisioned Throughput** commitment. | Bills the same whether Cymbal serves 1 conversation or 1,000,000. | Sets your **monthly floor** and asks: *is utilization high enough to justify fixed overhead?* |
| **Per-query costs** | Fresh & cached input tokens, thinking & visible output tokens, session events, memory writes/reads, search grounding queries, code-exec seconds, query embeddings. | Scales linearly with request volume. | Sets your **marginal unit economics** per interaction. |
| **Between buckets (`Runtime`)** | **Agent Runtime compute** (`vCPU` + `GiB` measured to the nearest second, idle-free). | Tracks **active concurrency** rather than strict per-request billing—doubling request count does not automatically double runtime compute if concurrency overlaps or finishes faster. | Rewards fast execution and clean resource release. |

Finally, compute **cost per successful task**—allocating both fixed and variable spend strictly across the **tasks actually completed**, not raw failed or retried calls.

---

## 2. Worked Example: From 12 Assumptions to Monthly Line Items

Every defensible estimate begins by writing down explicit, auditable workload assumptions:

| Workload Parameter | Cymbal Support Assumption |
| :--- | :--- |
| **Monthly volume** | `100,000` conversations/month |
| **Triage model (`Gemini 3.1 Flash-Lite`)** | `1` call/conversation (`500` input tokens, `20` output tokens) |
| **Agent calls (`Gemini 3.5 Flash`)** | `5` calls/conversation (`500,000` calls/month total) |
| **Tokens per `3.5 Flash` agent call** | `30,000` cached input, `2,000` fresh input, `300` visible output, `500` thinking |
| **Session events** | `15` content events stored per conversation |
| **Long-term Memory Bank** | `2` stored + `4` retrieved per conversation; `1` Flash-Lite generation call (`1,000` in, `100` out) |
| **Search grounding** | `15%` of conversations grounded, averaging `2` search queries each |
| **Code execution sandbox** | `20,000` runs/month × `10 seconds` at `1 vCPU`, `1 GiB` |
| **Runtime footprint** | Equivalent to `2` instances at `2 vCPU`, `4 GiB` running around the clock |
| **Knowledge base embeddings** | `50M` tokens embedded at launch; `~20M` tokens re-embedded & queried monthly |
| **Evaluation sampling** | `5%` of conversations (`5,000`) judged by `Gemini 2.5 Flash` (`3,000` in, `300` out) |
| **Escalation desk** | `200` support specialists licensed on Gemini |

### Monthly Line-Item Calculation (Illustrative June 2026 Rates)

| Layer / Line Item | Calculation | Monthly Cost |
| :--- | :--- | ---: |
| **Model:** `3.5 Flash` cached input | `500,000 × 30,000 = 15B tokens × \$0.15/1M` | `\$2,250` |
| **Model:** `3.5 Flash` fresh input | `500,000 × 2,000 = 1B tokens × \$1.50/1M` | `\$1,500` |
| **Model:** `3.5 Flash` output *(visible + thinking)* | `500,000 × 800 = 400M tokens × \$9.00/1M` | `\$3,600` |
| **Model:** `Flash-Lite` triage | `50M in × \$0.25/1M + 2M out × \$1.50/1M` | `\$16` |
| **Cache:** Explicit cache storage & rebuilds | `0.03M tokens × \$1.00/1M/hr × 720 hrs + rebuilds` | `\$22` |
| **Runtime:** Agent Runtime compute | `2,880 vCPU-hrs × \$0.0864 + 5,760 GiB-hrs × \$0.009` | `\$301` |
| **Runtime:** Code execution sandbox | `~56 vCPU-hrs & GiB-hrs` at same rates | `\$5` |
| **State:** Sessions | `1.5M events × \$0.25/1,000` | `\$375` |
| **State:** Memories stored | `200,000 × \$0.25/1,000` | `\$50` |
| **State:** Memories retrieved | `400,000 × \$0.50/1,000` | `\$200` |
| **State:** Memory generation tokens | `100M in + 10M out` on `Flash-Lite` | `\$40` |
| **Grounding:** Google Search | `(30,000 - 5,000 free) = 25,000 × \$14/1,000` | `\$350` |
| **Retrieval:** Vector Search nodes | Minimal continuous configuration | `\$100` |
| **Retrieval:** Monthly embeddings | `~20M tokens × \$0.15/1M` | `\$3` |
| **Evaluation:** Autorater judge tokens | `15M in + 1.5M out` on `2.5 Flash` | `\$8` |
| **Platform:** Gemini escalation seats | `200 × \$30` | `\$6,000` |
| **Total Monthly Spend** | **All layers combined** | **`\$14,820`** |

At `100,000` conversations per month:
- **All-in cost per conversation:** `~15 cents` (`\$14,820 ÷ 100,000`)
- **Platform-only cost (excluding seats and Vector Search nodes):** `~8.7 cents` per conversation

```mermaid
xychart-beta
    title "Cymbal Support Monthly Cost by Layer (USD)"
    x-axis ["Model + Cache", "Gemini Seats", "Agent State", "Grounding", "Runtime + Code", "Retrieval", "Eval"]
    y-axis "USD / Month" 0 --> 8000
    bar [7388, 6000, 665, 350, 306, 103, 8]
```

### Three Critical Readings of the Cost Breakdown
1. **Model tokens are barely half the bill:** Budgeting `\$7,366` of raw model inference alone covers only **~50%** of a `\$14,820` month—making concrete why ignoring seats and supporting services wrecks budgets.
2. **Explicit caching is the quiet hero:** Without caching, those `15B` preamble tokens would bill fresh at `\$1.50/1M` (**`\$22,500`**) instead of `\$2,272` (`\$2,250` read + `\$22` storage)—saving **over `\$20,000/month`** while one-time KB ingestion (`\$7.50`) barely registers.
3. **The non-token long tail adds up quickly:** State (`\$665`), grounding (`\$350`), runtime (`\$306`), retrieval (`\$103`), and eval (`\$8`) add **~`\$1,400/month`** here—and state charges scale rapidly into a dominant cost line at higher conversational turn counts.

---

## 3. Six-Step Estimation Recipe & Stress Testing

Rebuild this estimate for **any** new agentic workload using six repeatable steps:

1. **Count the work:** Monthly conversations (or tasks) × model calls per conversation.
2. **Size each call:** Break down cached input, fresh input, visible output, and thinking tokens at each model's rates.
3. **Count the state:** Session content events, Memory Bank writes/reads, and background memory-generation tokens.
4. **Count the extras:** Grounding search queries past any free tier, code-execution seconds, and monthly embeddings.
5. **Add fixed lines:** User seats, continuous Vector Search nodes, explicit cache storage, and any PT commitments.
6. **Divide by *successful* tasks** (not raw requests) to establish true cost per resolved outcome.

### Stress-Testing Sensitivity Before Committing

| Stress Test Scenario | Budget Impact | Why It Matters |
| :--- | :--- | :--- |
| **Cut thinking `500 -> 200` tokens/call** | `3.5 Flash` output drops **`\$3,600 -> \$2,250`** (**`-\$1,350/mo`**) | Adjusting one thinking parameter yields immediate savings because thinking bills at output rates. |
| **Double volume `100K -> 200K` conversations** | Variable spend roughly doubles while fixed costs hold -> unit cost drops **`~15¢ -> ~12¢`** | Fixed overhead amortizes cleanly as real adoption grows. |
| **Double grounded share `15% -> 30%`** | Grounding jumps **`\$350 -> \$770`** *(more than 2×)* | Fixed `5,000`-query free allowance covers a smaller fraction as total search queries double. |
| **Drop explicit context caching** | Total bill surges by **`+\$20,000+/mo`** | Losing prefix caching on large repeated system/policy prompts is the single worst optimization regression. |

---

## 4. Choosing How to Pay (`Cymbal Support` Decision) & Bridging to `agents-cli`

Using this full-stack view, Cymbal Support maps each slice to its most cost-effective consumption mode:
- **Live customer chat stays on `Standard PayGo`:** Cymbal's monthly spend places it in **Tier 3**, providing `10M TPM` headroom on `Gemini 3.5 Flash` with zero reservation lock-in.
- **Latency-tolerant evaluation & memory generation shift to `Flex` / `Batch` (`~50% off`):** Modest savings at `100K` volume, compounding rapidly as Cymbal adds nightly summarizations and bulk backfills.
- **`Priority PayGo` (`1.8×–2×`) only during peak-season spikes** on critical interactive paths, tagged via `trafficType` so downgrades are easy once traffic normalizes.
- **Defer `Provisioned Throughput` until traffic stabilizes:** Sizing Cymbal's voice pilot requires **17 GSUs (`\$34,000/month`)**—exceeding the entire current monthly bill! Start on PayGo, observe live utilization, and reserve GSUs only once steady baseline demand pays off.

In **`agents-cli` (`google-agents-cli-eval` & `google-agents-cli-observability`)**, this six-step recipe pairs directly with `Measure tokens and latency` (`hillclimb.md`): measure `prompt`, `output`, `thinking`, `cached`, and multi-turn turn/event counts across 3 fixed `train` runs, label dollar calculations strictly as **estimates** anchored to dated rate cards, and verify actual multi-layer usage in deployed observability dashboards.

---

## 5. Applying These Principles From Scratch in Any New Project

Adopt this estimation workflow before scaling any new agentic application:

1. **Separate Fixed Floors From Unit Economics in SDD Specs:**
   - Capture per-successful-task cost targets (`<= target cents/resolved task`), fixed monthly ceilings (`seats + serving nodes`), and caching/thinking budgets in initial specs (`Given / When / Then`).
2. **Never Budget "Model Tokens Only":**
   - Always include **Agent Runtime**, **Sessions/Memory**, **Vector Search/Retrieval**, **Grounding**, **Evaluation judges**, and **Operator Seats** alongside model inference.
3. **Run Sensitivity Tornado Checks Before Locking Architecture:**
   - Vary thinking depth, cache hit rate, grounding share, and monthly volume (`0.5×`, `1×`, `2×`) against your estimator to identify which single assumption dominates unit cost.
4. **Automate Estimator & Stress-Test Assertions Offline With `unittest`:**
   - Implement your six-step BOM calculator as a pure Python module with externalized regional rate configs and validate fixed vs. variable scaling, free-tier deductions (`5,000` grounding queries), cache savings, and cost-per-successful-task division in offline `unittest` suites.
