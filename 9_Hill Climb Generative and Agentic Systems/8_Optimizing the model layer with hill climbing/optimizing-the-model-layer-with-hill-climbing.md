# Optimizing the Model Layer With Hill Climbing

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Hill climbing the model and prompt layers`)
> **Lesson:** 8 — Optimizing the model layer with hill climbing

## Purpose of This Document

Because swapping a foundation model or dialing up reasoning depth takes minutes, the **Model layer** is often the first lever engineering teams reach for during hill climbing. Yet uninformed model upgrades bloat latency and cost on simple requests, custom temperature tweaks can destabilize modern thinking models, and jumping prematurely into fine-tuning locks teams into slow, expensive iterations. This guide explains *how* model-tier selection, reasoning-level tuning, sampling defaults, and **Parameter-Efficient Fine-Tuning (PEFT / LoRA)** fit into disciplined hill climbing—and *when* to use or avoid each lever.

---

## What This Document Covers

1. **Model Selection & Capability Tiers:** Balancing quality, latency, and cost across flagship, mid-size, and lightweight models, plus open-weight vs. proprietary trade-offs.
2. **Reasoning Levels & Generation Parameters:** Using thinking depth as a quality/latency dial while keeping default sampling parameters intact for thinking models.
3. **Why Model Swaps Require Full Re-Evaluation:** Accounting for cross-layer ripple effects across prompts, tool calls, and context.
4. **Fine-Tuning & PEFT (LoRA):** Weighing token/latency savings on narrow, high-volume workloads against training data risks, catastrophic forgetting, and slow iteration cycles.
5. **Bridging to `agents-cli` (`google-agents-cli-eval`):** Model-tier sanity checks, thinking-budget cost/latency optimization, and removing dead model-specific rules.
6. **Applying These Principles From Scratch in Any New Project:** Practical sequence for selecting, benchmarking, and upgrading models cleanly.

---

## 1. Model Selection and Tier Trade-Offs

The simplest model-layer hypothesis is swapping the underlying foundation model. Models generally divide along two orthogonal axes:
1. **Capability Tier:** Trading output quality against latency and inference cost.
2. **Availability / Hosting Model:** **Open-weight** models (which you can self-host and inspect or modify directly) versus **proprietary** models (served through managed APIs where weights cannot be modified).

| Model Tier | Quality | Latency and Cost | Typical Hill Climbing Role |
| :--- | :--- | :--- | :--- |
| **Flagship (large)** | Highest | Highest | Unblocking complex reasoning ceilings; running diagnostic oracle checks to verify eval quality. |
| **Balanced or mid-size** | Medium | Medium | Strong starting baseline balancing capability, cost, and speed across mixed workloads. |
| **Small or lightweight** | Lower | Lowest | Cutting latency and token spend once quality is proven—or routing simple sub-tasks cheaply. |

### The Real Optimization Target
A flagship model may crack hard edge cases that a lightweight model misses, yet it charges extra latency and spend on **every single request**, including straightforward queries. As a result, hill climbing the model layer moves in *both* directions depending on your objective:
- **Climbing up** when trajectory RCA proves base reasoning capacity cannot solve the task.
- **Climbing down** to find the **smallest, fastest model that still satisfies your quality threshold**, turning excess headroom into dramatic cost and latency wins.

---

## 2. Reasoning Levels, Generation Parameters, and Ripple Effects

Beyond swapping models, modern foundation models expose configuration controls inside the Model layer:

### Reasoning Levels (Thinking Budget)
Many modern models provide configurable **reasoning levels** (thinking budgets) that allocate internal thought tokens before generating the visible response:
- **Turning reasoning up** improves accuracy on complex multi-step planning, math, code, or subtle tool-selection decisions—at the price of higher latency and token cost for those extra internal thought tokens.
- **Turning reasoning down** cuts latency and token spend when tasks are straightforward or structured.

Think of reasoning depth as a **precision dial**: raise it when reasoning depth is the diagnosed bottleneck, and lower it when cost or responsiveness limits user experience.

### Generation Parameters (`temperature` and Sampling Defaults)
Historically, tweaking sampling settings such as `temperature` was a standard early optimization habit. For **thinking models**, however, leaving **default generation parameters (especially temperature)** untouched is generally best practice because those models were trained and aligned to produce optimal internal thinking trajectories under their default decoding settings. Overriding defaults arbitrarily can destabilize reasoning quality rather than improving it.

### Hold Everything Else Constant and Re-Run Everything
When testing a model swap or reasoning-level adjustment during hill climbing:
- **Change only the model setting**—do not edit prompts or tools in the same round.
- **Re-run the entire fixed evaluation against your baseline.** Even when prompts and tool schemas stay byte-for-byte identical, a new model interprets instructions, formats arguments, and handles context slightly differently, rippling across downstream steps.

```mermaid
flowchart TD
    Start["Trajectory RCA Points to Model Layer"] --> Q1{"Is Current Quality\nBelow Goal?"}
    Q1 -- "Yes" --> Up["Test Higher Reasoning Level\nor Larger Tier (Keep Defaults)"]
    Q1 -- "No (Quality Met;\nOptimize Cost/Latency)" --> Down["Test Lower Reasoning Level\nor Smaller Model Tier"]
    Up --> Eval["Hold Prompts/Tools Constant\nRe-run Full Train + Holdout Eval"]
    Down --> Eval
    Eval --> Q2{"Improved Target\nWithout Regressing Guardrails?"}
    Q2 -- "Yes" --> Keep["Promote New Model Baseline"]
    Q2 -- "No" --> Cheaper{"Exhausted Prompt, Tool,\nContext & Agent Layers?"}
    Cheaper -- "No" --> Other["Revert & Climb Non-Weight\nToolbox Layers First"]
    Cheaper -- "Yes & Task is\nNarrow + High-Volume" --> PEFT["Consider PEFT / LoRA\nOnly as Late-Stage Optimization"]
```

---

## 3. Fine-Tuning and Parameter-Efficient Fine-Tuning (PEFT)

When foundation-model swaps and reasoning adjustments hit a wall, teams sometimes consider modifying weights directly through fine-tuning. Before choosing this path, understand the two primary mechanisms and why fine-tuning sits at the **very back** of the hill-climbing queue:

| Technique | How It Works | Resource Profile |
| :--- | :--- | :--- |
| **Full fine-tuning** | Updates **all** model parameters across your training dataset. | Most expensive, slowest to train and re-iterate, and highest operational complexity. |
| **Parameter-Efficient Fine-Tuning (PEFT)** | Injects a small set of trainable adapter parameters while leaving base model weights frozen. **LoRA (Low-Rank Adaptation)** is the most common PEFT method. | Faster and cheaper than full fine-tuning, yet still far heavier than outer-loop changes. |

### Why Fine-Tuning Is Rarely Right Early On
In early hill climbing, you possess far faster, reversible levers—model swaps, system instructions, few-shot examples, tool design, RAG/context management, and agent decomposition. Almost every defect that *looks* like it needs custom weights actually turns out to live in one of those outer layers.

### When LoRA Makes Genuine Sense
**LoRA** has one compelling late-stage niche: **highly repetitive, narrow, high-volume tasks** (executed millions of times). By baking rigid formatting rules or domain conventions into adapter weights, you can strip lengthy prompt instructions out of every inference call, substantially cutting input tokens, cost, and latency—while accepting that the result becomes a **single-task specialist model**.

### Three Serious Risks of Fine-Tuning
1. **Training data quality:** A fine-tuned model mirrors its dataset mercilessly. Subtle labeling bugs, contradictions, or edge-case skew are easy to introduce and notoriously difficult to trace once baked into weights.
2. **Catastrophic forgetting:** Optimizing weights on a narrow distribution degrades general reasoning and unrelated capabilities—the model gets better at the target task while silently getting worse at everything else.
3. **Slow and expensive iteration:** Every training job consumes heavy compute and wall-clock time, and maximizing quality typically requires testing many hyperparameter configurations across multiple tuning jobs—destroying the fast feedback loop that makes hill climbing effective.

**Bottom line:** Reach for PEFT/LoRA *only* after exhausting cheaper toolbox layers, when the task is stable and narrow, and when production scale guarantees the token/latency savings outweigh tuning risk.

---

## 4. Bridging Model Optimization to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` hill climbing workflow (`google-agents-cli-eval/references/hillclimb.md`) applies these model-layer principles with concrete engineering safeguards:

- **Sanity-checking the eval suite with a stronger model:** Before investing rounds optimizing prompts or weights, run a temporary test with a **stronger model or higher thinking budget** on the same cases. A stronger configuration *should* score higher; if it doesn't, suspect a **broken grader** or **ambiguous test cases** rather than an incapable agent—then revert after diagnosing.
- **User agreement before permanent model changes:** Changing the production model affects pricing, quotas, and latency contracts, so `agents-cli` treats permanent model switches as explicit user-agreed decisions rather than silent side tweaks.
- **Cost & latency levers without fine-tuning:** Once quality hits threshold, test stepping down **model tier** or **lowering/disabling thinking budget** on tasks that don't require deep reasoning, holding `train` and `holdout` quality scores within baseline noise and measuring tokens (prompt, output, thinking, and cached) plus warm latency across **3 fixed runs** before keeping the change.
- **Cleaning up model-specific prompt debt:** When upgrading or swapping models, prune prompt rules and workarounds originally written to compensate for an *older* model's quirks—contradictory legacy rules degrade newer models and waste context tokens.

---

## 5. Applying These Principles From Scratch in Any New Project

Adopt this practical discipline whenever choosing and tuning models in a brand-new agent project:

1. **Lock Functional Specs Before Picking Models (SDD & Gherkin):**
   - Write behavioral acceptance scenarios (`Given / When / Then`) and latency/cost targets upfront so model selection is measured against fixed business outcomes rather than subjective output preferences.
2. **Start With a Balanced Baseline & Default Decoding Settings:**
   - Benchmark a mid-size/balanced tier first with default sampling settings (especially for thinking models), measuring both quality and baseline run-to-run noise across `train` and `holdout` splits.
3. **Run One-Click "Oracle Ceiling" Checks Early:**
   - Temporarily test a flagship tier + higher thinking level once early on to separate *"the model can't reason through this yet"* from *"our tool schemas, RAG context, or evaluation grader is broken."*
4. **Defer Weight Tuning Until Outer Layers Are Proven Clean:**
   - Require documented evidence that Prompts (Layer 2), Tools/Skills (Layer 3), Context/RAG (Layer 4), and Agent Topology (Layer 5) are already clean before proposing LoRA/PEFT, and isolate any specialist LoRA endpoint strictly to its validated narrow workload.
5. **Automate Offline Regression Guards Across Model Changes:**
   - Run deterministic offline unit tests (tool schema parsing, state contracts, output format validators) automatically whenever swapping models or tuning thinking budgets, before launching full LLM evaluation sweeps.
