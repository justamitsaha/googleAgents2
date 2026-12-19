# Refining Prompt Engineering and Optimization

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Hill climbing the model and prompt layers`)
> **Lesson:** 9 — Refining prompt engineering and optimization

## Purpose of This Document

Prompts are the fastest artifact to edit in an agent, making them an irresistible target during hill climbing. Yet on modern foundation models, ornate manual prompt crafting yields diminishing returns, and pushing automated prompt optimizers too hard easily overfits a test suite. This guide explains **which** manual prompting habits still pay off (**in-distribution prompting** and **error-targeted prompt refinement**), **how** automated meta-prompt optimization works as an inner hill-climbing loop, and **how** to defend against optimization instability and holdout overfitting.

---

## What This Document Covers

1. **Prompt Engineering in the Modern Model Era:** Why gains from intricate wording tweaks have narrowed, and the three core levers for agents (instructions, few-shots, output schema constraints).
2. **Two High-Leverage Manual Techniques:** Letting the model adapt prompts **in-distribution** and perform **failure-driven prompt refinement**.
3. **Automated Prompt Optimization:** The four-step meta-prompt hill-climbing workflow.
4. **Generalization vs. Overfitting & Instability:** Protecting holdout integrity, avoiding repeated holdout peeking, and knowing when to stop climbing.
5. **Bridging to `agents-cli` (`google-agents-cli-eval`):** Opt-in `eval optimize` (GEPA) split hygiene, zero-leakage instruction edits, and prompt-bloat pruning.
6. **Applying These Principles From Scratch in Any New Project:** Practical sequence to structure prompts, dataset splits, and offline schema tests cleanly.

---

## 1. Prompt Engineering: Focus on What Still Moves the Needle

For an agentic system, **prompt engineering** centers on three concrete elements:
- **Refining system instructions** (roles, decision rules, edge-case constraints)
- **Adding few-shot examples** (demonstrating desired reasoning or tool-call patterns)
- **Specifying output schema constraints** (enforcing valid structured data formats)

Modern foundation models follow clear natural language instructions reliably out of the box, so elaborate manual phrasing tricks deliver far smaller marginal gains than they did on older models. Prompt tuning remains useful, but it should never displace deeper fixes in tools, context/RAG, or agent architecture when trajectory diagnosis points elsewhere.

### Two Techniques That Still Pay Off Quickly
Both high-leverage techniques below share one insight: **let the target model help improve its own prompt.**

1. **In-Distribution Prompting:**
   Foundation models respond most reliably to prompts written in a style and structure that closely matches their training distribution ("in-distribution"). Instead of guessing what phrasing a model prefers, ask it to rewrite your instructions while keeping every requirement intact:

   ```text
   Rewrite the following instructions in the clearest form you would prefer to receive them,
   preserving every requirement:

   <your prompt>
   ```

2. **Prompt Refinement (Anchored to Real Errors):**
   Rather than editing prompts speculatively, tie every instruction change to an observed trajectory failure. Feed the model its current instructions, the exact input that failed, and the wrong output it produced, then ask it to patch the gap:

   ```text
   Here is an instruction, an input, and an incorrect output.
   Revise the instruction so this error does not happen again:

   <instruction> / <input> / <wrong output>
   ```

   *(Important guardrail: extract the **general behavioral rule** from the suggested revision—never embed raw evaluation inputs or memorized answers directly into production instructions.)*

---

## 2. Automated Prompt Optimization

**Automated prompt optimization** turns prompt tuning into a programmatic hill-climbing loop driven by a **meta-prompt** and an evaluation dataset. Instead of a developer manually drafting variants, a model inspects past prompt attempts alongside failure metrics and synthesizes stronger candidates automatically.

```mermaid
flowchart TD
    Start["Initial Prompt + Optimization Dataset"] --> P["1. Propose Candidate Prompt\n(Meta-Prompt Uses Performance Issues & History)"]
    P --> E["2. Evaluate Candidate\n(Run Against Optimization Dataset)"]
    E --> C{"3. Score Improved Over\nCurrent Best Benchmark?"}
    C -- "Yes" --> Save["Save as Best Prompt"]
    C -- "No" --> Discard["Reject & Revise Strategy"]
    Save --> Stop{"Stop Optimization\nCycles?"}
    Discard --> Stop
    Stop -- "No" --> P
    Stop -- "Yes" --> Holdout["4. Confirm on Separate\nHoldout Set (Final Gate)"]
    Holdout --> Pass{"Improved on\nHoldout Set?"}
    Pass -- "Yes" --> Gen["Generalization (Pass)\nShip Prompt"]
    Pass -- "No" --> Over["Overfitting (Fail)\nAdd Diverse Cases & Restart"]
```

### The Four-Step Optimization Loop
1. **Propose a candidate:** A meta-prompt reads error patterns and prior candidate results to generate an updated prompt.
2. **Evaluate the candidate:** Score the candidate across your optimization dataset.
3. **Compare and keep or reject:**
   - If the target metric improves, promote the candidate as the new best prompt and iterate further.
   - If quality or guardrail metrics drop, reject it and generate a new candidate.
4. **Confirm on a holdout set:** Once optimization cycles finish, validate the winning prompt once against a separate **holdout dataset** that played zero role in candidate generation or selection.

Over many automated rounds, this systematic search often outperforms hand-tuned prompts—provided you control its two major failure modes: **overfitting** and **score instability**.

---

## 3. Generalization vs. Overfitting and Score Instability

Because an automated optimizer sees exact scores on the optimization dataset round after round, it can discover hyper-specific phrasing or quirky rules that maximize scores on *those exact cases* while degrading behavior on real user queries.

| Holdout Validation Outcome | What Happened | Next Engineering Action |
| :--- | :--- | :--- |
| **Generalization (pass)** | Gains on the optimization set carry over to the unseen holdout set. | Safe to promote the optimized prompt. |
| **Overfitting (fail)** | Optimization score rose, but holdout score stayed flat or dropped. | Reject the overfit prompt; broaden and diversify the optimization dataset before restarting. |

### Two Critical Warnings About Automated Optimization
- **Do not burn your holdout set through repeated peeking:** Checking the holdout score, discovering overfitting, tweaking the dataset, and restarting against the *same* holdout set over and over eventually leaks holdout signal into your process—turning the holdout set into an unacknowledged training split whose scores can no longer be trusted.
- **Expect wandering scores and stop early:** Automated prompt optimization is **noisy and unstable**; candidate scores often jump up and down unpredictably from round to round rather than climbing smoothly. Chasing the last fraction of a percentage point on the optimization split almost always buys fragile **overfitting** rather than genuine production quality.

---

## 4. Bridging Prompt Optimization to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` evaluation workflow (`google-agents-cli-eval/references/hillclimb.md`) enforces strict dataset boundaries around both manual refinement and automated optimization:

- **Three-way split discipline for `eval optimize`:** `agents-cli eval optimize` (GEPA) is **opt-in** (only executed when explicitly requested). To keep the holdout set completely isolated, pass your training set as `train_dataset` and a separate slice of training cases as `validation_dataset` in the optimizer config—leaving the `holdout` (`test`) file untouched until final grading.
- **Zero-leakage rule during error refinement:** Whether refining prompts manually or via model feedback, fix the underlying capability in **general terms**. Keep transcripts, judge rationales, dataset inputs, and reference answers strictly out of system instructions and agent-readable files.
- **Pruning prompt bloat as a cost/latency lever:** Iterative prompt patches pile up redundant, dead, or contradictory rules (especially rules added for older models). When optimizing for cost or latency while holding quality steady, audit and strip conflicting or redundant prompt rules so every inference call stays lean.

---

## 5. Applying These Principles From Scratch in Any New Project

Establish clean prompt-layer hygiene before running your first optimization experiment:

1. **Anchor Instructions to Behavioral Specs & Schemas (SDD):**
   - Define output schemas deterministically (types, enums, required fields) and write behavioral `Given / When / Then` acceptance scenarios before tuning prompt prose—schemas and deterministic validators absorb structural rules that verbose wording handles poorly.
2. **Isolate `train`, `validation`, and `holdout` Data From Day One:**
   - Partition datasets before running any prompt search (`train` for failure inspection, `validation` for iterative candidate selection if running automated optimization, and a strict read-only `holdout` gate evaluated only at final promotion).
3. **Start Simple: In-Distribution + Failure-Driven Refinement First:**
   - Ask the target model to normalize your initial prompt in-distribution, establish a multi-run baseline to measure noise, and refine only specific error clusters diagnosed in trajectories before introducing automated meta-prompt optimization.
4. **Enforce a Stopping Rule & Prompt Hygiene Pass:**
   - Stop optimizing as soon as target metrics clear noise on `train` and generalize to `holdout`—never chase tiny marginal ticks on `train`, and periodically prune conflicting rules accumulated across rounds.
5. **Pair Prompt Edits With Offline Deterministic Checks:**
   - Run fast offline tests verifying output schema parsing, required boundary constraints, and tool invocation formatting on every instruction change before spending budget on full LLM eval sweeps.
