# Managing and Optimizing Costs

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Managing latency and cost`)
> **Lesson:** 23 — Managing and optimizing costs

## Purpose of This Document

When teams treat cost as a finance review at launch time rather than an engineering metric during hill climbing, they frequently spend weeks perfecting prompts, few-shot bundles, larger models, and verification loops—only to discover the resulting agent is financially unviable at production volume. This guide explains **why inference cost belongs inside your evaluation plan from day one**, **how common quality levers drive token and call growth**, **why latency optimizations double as cost wins**, and **how to measure multi-turn token economics accurately in `agents-cli`**.

---

## What This Document Covers

1. **Cost as a First-Class Engineering Metric:** Tracking input tokens, output tokens, model-call counts, and estimated dollar spend alongside accuracy from baseline onward.
2. **The Cost Impact of Quality Levers vs. Latency Synergy:** Weighing why few-shots, flagship models, and verification loops add cost, while token and turn reductions cut both latency (`TTFT`/`TTLT`) and spend simultaneously.
3. **Bridging Cost Optimization to `agents-cli` (`google-agents-cli-eval` & Observability):** Accounting for prompt, output, thinking, and cached tokens across multi-turn sessions and coordinating framework-neutral cost levers.
4. **Applying These Principles From Scratch in Any New Project:** Practical steps to codify unit-economics budgets in specs and verify payload/call efficiency offline.

---

## 1. Cost Metrics and Expectations From Day One

Treat inference cost as a **technical engineering metric**, never a post-launch finance afterthought. An accuracy gain that breaks unit economics at production traffic is not shippable.

Whenever a hill-climbing experiment changes quality, evaluate its resource footprint across four explicit dimensions:
1. **Input tokens** (system instructions, tool schemas, conversation history, retrieved RAG chunks, few-shots)
2. **Output tokens** (visible response tokens plus internal thinking tokens where applicable)
3. **Number of model calls** (extra planning hops, tool round-trips, retries, or verification turns)
4. **Total estimated cost in dollars** (calculated from token counts and published model list rates—and always labeled clearly as an estimate)

---

## 2. How Quality Levers Raise Cost — and Why Latency Fixes Lower It

Every accuracy lever carries an identifiable token or call multiplier. Making that price explicit keeps hill climbing honest:

| Quality Lever | Cost Mechanism | Why Cost Rises |
| :--- | :--- | :--- |
| **Few-shot examples** | Increases prompt length | Adds input tokens on **every** model call inside the conversation or loop. |
| **Larger model** | Raises unit token price | Higher dollar rate per input and output token across both easy and hard traffic. |
| **Verification loop** | Multiplies call count | Adds at least one extra model invocation (plus any retry turns triggered when verification fails). |

### The Cost–Latency Flywheel
Fortunately, reducing latency and cutting cost usually push in the **exact same direction**:
- **Fewer input tokens** lower per-token input billing *and* typically reduce prefill time (**`TTFT`**).
- **Fewer generated output and thinking tokens** lower output billing (often priced higher per token than inputs) *and* cut generation time (**`TTLT`**).
- **Fewer turns and merged tool calls** cut repeated context re-reads across every step in a trajectory.

```mermaid
flowchart TD
    Edit["Candidate Hill-Climbing Change"] --> EvalQ["Measure Quality\n(Train & Holdout vs. Noise)"]
    Edit --> EvalC["Measure Latency & Cost\n(Input, Output, Thinking, Cached Tokens & Calls)"]
    EvalQ --> Gate{"Quality Meets Goal\n& Cost Viable at Scale?"}
    EvalC --> Gate
    Gate -- "Quality Up, Cost Too High" --> Opt["Optimize Efficiency Levers\n(Tier, Thinking Budget, Caching, Pruning, Fewer Turns)"]
    Opt --> EvalC
    Gate -- "Both Pass" --> Ship["Promote Balanced Change"]
```

---

## 3. Bridging Cost Optimization to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` cost/latency guidance (`google-agents-cli-eval/references/hillclimb.md`) makes token measurement concrete and guards against misleading single-turn estimates:

- **Account for all token types across 3 fixed `train` runs:** Because standard eval grade summaries do not automatically print per-case token spend, measure **prompt, output, and thinking tokens** summed across every model call on a fixed set of `train` inputs (**3 runs before and 3 runs after** each change), while explicitly tracking **cached tokens**.
- **Include multi-turn follow-ups in cost tests:** Prompt prefix caching and context compaction effects only show up across **multi-turn sessions**, so benchmarking only single-turn requests hides huge cost differences on conversational or multi-step agents.
- **Pull coordinated, framework-neutral cost levers while holding a quality floor:**
  1. **Model tier:** Test a smaller/faster tier where quality stays within baseline noise.
  2. **Thinking budget:** Reduce reasoning depth or turn it off on straightforward steps.
  3. **Instruction size:** Strip duplicated, obsolete, or contradictory rules (especially legacy model workarounds).
  4. **Tool output size:** Return only fields the agent actually consumes; trim or paginate large responses.
  5. **Tool count:** Give each agent/subagent only the tools its subtask uses (every attached tool schema is billed on every call).
  6. **Caching:** Stabilize long prefixes (system instructions, shared docs, static tool lists) across turns.
  7. **Fewer turns and tool calls:** Merge tools always called together and clarify stopping conditions once sufficient information is gathered.
- **Verify deployed spend (`google-agents-cli-observability`):** Once deployed to a dev environment, inspect observability token and cost dashboards to confirm real traffic aligns with local estimates.

---

## 4. Applying These Principles From Scratch in Any New Project

Design cost visibility into any new agent project before running your first optimization loop:

1. **Include Cost & Call Ceilings in SDD / Gherkin Specs:**
   - Capture unit-economics expectations upfront alongside accuracy (`Given a standard support query, When handled by the agent, Then total calls <= N and estimated cost stays within target bounds`) so unviable architectures are caught early.
2. **Track Composite Objectives (`Quality`, `Latency`, `Cost`):**
   - Use an explicit composite score (`quality - (weight_cost * cost) - (weight_latency * latency)`) locked upfront with stakeholders so accuracy gains are weighed honestly against runtime cost.
3. **Budget Tool Schemas & Payloads Like Code Dependencies:**
   - Review every new tool schema and return payload for token bloat; keep only essential fields so every turn stays lean.
4. **Verify Token-Trimming Boundaries Offline First:**
   - Add deterministic offline `unittest` checks for response payload filtering, field allowlists, max page sizes, and instruction/prefix stability before running multi-run live LLM benchmarks.
