# Getting Started with Hill Climbing

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Introducing hill climbing and the process`)
> **Lesson:** 2 — Getting started with hill climbing

## Purpose of This Document

Improving a generative or agentic system by tweaking prompts, swapping models, or adjusting tools on intuition often looks productive in the moment while quietly breaking edge cases elsewhere. This guide explains **why** disciplined, data-backed hill climbing prevents silent regressions, **where** hill climbing sits relative to ad hoc testing and static measurement, and **how** to decide whether a system's risk and autonomy justify the investment of a full hill-climbing loop.

---

## What This Document Covers

1. **What Hill Climbing Means for Generative and Agentic Systems:** The local-search ("hiker in thick fog") mental model and why the outer measure-change-measure loop works without retraining weights.
2. **Why Measurement—Not Editing—Is the Discipline:** How changing one variable at a time against a fixed evaluation eliminates attribution guesswork and silent regressions.
3. **The Evaluation Maturity Pyramid:** Progression from anecdotal "vibe checking" to systematic measurement to scientific hypothesis-driven hill climbing.
4. **Deciding When Hill Climbing Is Worth the Investment:** Six readiness conditions, anti-patterns (imminent redesigns, unclear goals), and how autonomy dictates required rigor.
5. **Bridging to `agents-cli` Evaluation Workflows:** How `agents-cli` implements train/holdout splits, baseline noise estimation, and single-change rounds.
6. **Applying These Principles From Scratch in Any New Project:** Actionable steps to embed measurable specs, deterministic boundaries, and offline verification into a new agent codebase.

---

## 1. Hill Climbing Overview: The Outer Optimization Loop

In classic computer science and optimization, **hill climbing** is a local-search strategy. Picture a hiker walking in thick fog who cannot see the whole mountain range and can feel only the slope immediately underfoot. Unable to jump straight to a distant peak they cannot see, the hiker tests a small step and keeps moving only if that step goes uphill.

Applied to generative AI and agentic workflows, **hill climbing is an outer loop wrapped around an existing system**:

1. **Measure** baseline performance using a fixed evaluation dataset and scoring criteria.
2. **Make one targeted change** (for example, clarifying an instruction, refining a tool description, or adjusting a workflow boundary).
3. **Measure again** on the exact same evaluation.
4. **Keep or revert:** Retain the change *only* if the measured metric moves in the right direction; if it drops or stays flat, revert it immediately.
5. **Repeat** until you hit your target threshold or measurable improvements plateau.

```mermaid
flowchart TD
    A["Baseline System + Fixed Evaluation"] --> B["Measure Baseline (Score, Latency, Cost)"]
    B --> C{"Meets Target Goal\nor Plateaued?"}
    C -- "No" --> D["Form Hypothesis & Make ONE Targeted Change"]
    D --> E["Re-run Fixed Evaluation"]
    E --> F{"Metric Improved\nBeyond Noise?"}
    F -- "Yes" --> G["Keep Change as New Baseline"]
    F -- "No (Flat or Regressed)" --> H["Revert Change"]
    G --> C
    H --> C
    C -- "Yes" --> I["Ship Validated System"]
```

### Why It Requires No Model Retraining
You do not need access to model weights, gradients, or fine-tuning infrastructure to hill climb an agent. Because the loop operates strictly on **observable inputs and outputs** around your existing system, any prompt, retrieval policy, tool schema, routing rule, or model configuration can be iteratively improved as long as two prerequisites hold:
- You have a **reliable way to measure** the property you care about (most commonly output quality, though the same loop works for latency, token cost, or tool accuracy).
- You have the **engineering discipline to revert** changes that feel clever but do not move the numbers.

---

## 2. Why Measurement Is the Core Discipline

Anyone can edit a prompt, tweak temperature, or swap a tool definition. What turns edits into hill climbing is that **every accepted change is backed by a number moving in the right direction on a fixed evaluation**.

Shipping changes on instinct fails quietly for three reasons:
- **Lost attribution:** When multiple edits happen at once—or when you only inspect a handful of outputs—you cannot tell which change actually helped and which change only looked harmless.
- **Hidden regressions:** Fixing one tricky prompt failure by eye frequently degrades other user inputs you did not re-check.
- **Illusion of progress:** Changing phrasing often changes output style without raising correctness, fooling reviewers into thinking the system improved.

Hill climbing intentionally trades a small amount of upfront iteration speed for **causal clarity**. At every single step, the team can definitively answer: *"Did this specific change improve the system?"*

---

## 3. The Evaluation Maturity Pyramid

Teams rarely start with rigorous optimization. Instead, evaluation practices typically evolve up a three-tier maturity pyramid as an application's users, scale, and business risk grow.

```mermaid
flowchart BT
    L1["Level 1: Anecdotal Evaluation ('Vibe Checking')\nSpot-check outputs by eye; misses long-tail failures"] --> L2["Level 2: Systematic Measurement\nDatasets + metrics for quality, cost, and latency; shows current state"]
    L2 --> L3["Level 3: Scientific Hill Climbing\nChanges treated as hypotheses; kept only when fixed evals validate them"]
```

| Maturity Stage | How Changes Are Evaluated | Primary Strength | Core Limitation |
| :--- | :--- | :--- | :--- |
| **1. Anecdotal ("Vibe Checking")** | Run manual spot tests, inspect outputs, and keep edits that look good on a single example. | Fast to start during early prototyping. | Lacks statistical power; completely misses the long tail of real-world failure modes. |
| **2. Systematic Measurement** | Evaluate against curated datasets with defined quality, cost, and latency metrics. | Accurately reveals *how* the system currently performs. | Passive reporting alone does not provide a structured loop to systematically drive scores higher. |
| **3. Scientific Hill Climbing** | Apply the scientific method: treat every edit as a hypothesis with a predicted outcome tested against a fixed eval plan. | Converts engineering from guesswork into repeatable, regression-proof progress. | Requires sustained investment in eval datasets, rubrics, and compute/time per iteration. |

At the top of the pyramid, an edit is no longer an ad hoc patch—it is a **controlled experiment**. You state why a change should improve a specific failure mode, run the evaluation, and let the data accept or reject your hypothesis.

---

## 4. Determining When a System Is Worth Hill Climbing

Because building datasets, maintaining grading rubrics, and running repeated evaluation cycles consume time, engineering effort, and inference budget, not every project belongs at the top of the maturity pyramid right away.

### When Heavy Hill Climbing Is *Not* Worth the Cost
Hold off on building a full hill-climbing loop when:
- **Impact is low and users are forgiving:** Internal helper tools where occasional misses carry minimal consequence rarely pay back rigorous optimization costs.
- **Objectives are still undefined:** If stakeholders cannot agree on what an ideal output looks like, automated scores will optimize for the wrong thing.
- **An imminent redesign is planned:** Polishing prompts or tool schemas right before replacing the underlying architecture wastes effort.
- **A human checks every output:** Tight human-in-the-loop (HITL) review acts as a safety net that catches system errors before action is taken, reducing the marginal value of squeezing out the last few percentage points of accuracy.

### Six Conditions That Justify Hill Climbing
Invest in a structured hill-climbing loop when most of the following hold true:
1. **Clear, defined purpose:** Objectives are concrete and aligned with intended product behavior.
2. **Shared stakeholder consensus:** Product, engineering, and domain experts agree on what constitutes "good" performance.
3. **Available evaluation assets:** Representative datasets and grading mechanisms already exist or can be created at reasonable cost.
4. **High risk or high organizational value:** Failures carry real financial, reputational, security, or operational consequences—or incremental quality unlocks major value.
5. **Architectural stability:** The core workflow is stable enough that improvements compound rather than being discarded in an upcoming rewrite.
6. **High automation:** The system executes with minimal human oversight, meaning consistent automated reliability matters directly.

### Why Autonomy Drives Required Rigor
Notice the sharp distinction around **automation**:
- Adding a human reviewer *reduces* the pressure to hill climb because mistakes are intercepted before harm occurs.
- Increasing agent **autonomy** *amplifies* the need to hill climb because no human safety net stands between an LLM decision and a real-world side effect (sending emails, modifying records, executing transactions).

A practical rule of thumb to calibrate how aggressively you should invest in hill climbing is to ask:

> **"How much damage can occur before a human has the chance to intervene?"**

The larger that potential blast radius, the higher up the evaluation maturity pyramid your system must operate.

---

## 5. How This Connects to `agents-cli` Hill Climbing

In the `agents-cli` evaluation workflow (`google-agents-cli-eval`), these conceptual rules translate directly into concrete engineering safeguards so the loop stays genuinely scientific rather than overfitting to a test suite:

- **Train vs. Holdout Isolation:** Evaluation cases are split into a **training set** (used to diagnose errors and generate hypotheses) and a **holdout/test set** (held aside and never read to craft fixes). A change is only valid if it improves—or preserves—performance on *both*, preventing prompt overfitting to memorized cases.
- **Baseline Noise Calibration:** Because LLM outputs and LLM-as-judge evaluations vary across runs, `agents-cli` recommends running the baseline evaluation 2–3 times before Round 1 to measure run-to-run variance. A candidate change should exceed that noise band rather than celebrating random luck.
- **One Lever Per Round:** Each round isolates a single targeted intervention (system instruction clarification, tool docstring improvement, parameter adjustment, or model/latency tuning), evaluates it, and records the delta before keeping or reverting.
- **Quality First, Then Cost and Latency:** Just as this lesson notes that hill climbing applies to *anything you can measure*, once quality meets threshold you can apply the same keep/revert discipline to latency and cost (e.g., pruning redundant tool calls or testing a faster model while enforcing a quality floor).

---

## 6. Applying These Principles From Scratch in Any New Project

When starting a new agentic or generative AI project from a blank repository, use this checklist to build a hill-climbing-ready foundation without over-engineering on day one:

1. **Quantify the Blast Radius First (Autonomy Audit):**
   - Before writing eval infrastructure, answer *"How much damage can happen before a human intervenes?"*
   - For low-risk internal prototypes, start at **Level 1/2** (lightweight smoke tests + small golden set). Commit to **Level 3** hill climbing as soon as the agent touches production customers, external APIs, or automated workflows.
2. **Define "Good" With Spec-Driven Development (SDD) & Gherkin Scenarios:**
   - Write concrete behavioral acceptance scenarios (`Given / When / Then`) and clear grading rubrics *before* tuning prompts so stakeholders align on what success means.
   - Ambiguous goals produce noisy metrics; crisp behavioral contracts make deterministic assertions and LLM-judge criteria straightforward.
3. **Lock Down Deterministic Boundaries Before Climbing:**
   - Freeze your evaluation dataset split (separating diagnostic `train` cases from protected `holdout` cases) and fix scoring thresholds before iterating.
   - Never modify an evaluation rubric mid-round just to make a failing edit look better; treat eval schema changes as a new baseline version.
4. **Enforce Single-Variable Hypothesis Commits:**
   - Treat every prompt edit, tool schema update, or routing change like a small, reversible commit tied to a hypothesis (*"Clarifying date-format rules in tool docstring X will fix failure cluster Y without hurting holdout pass rate"*).
   - Measure baseline variance first, then keep only edits whose improvement beats noise on both `train` and `holdout` runs—revert everything else immediately.
5. **Automate Offline Verification Before Live Deployment:**
   - Run deterministic unit checks (schema validation, tool mock contracts, state invariants) offline in local/CI pipelines on every change, and gate production promotion on reproducible evaluation runs rather than manual spot checks.
