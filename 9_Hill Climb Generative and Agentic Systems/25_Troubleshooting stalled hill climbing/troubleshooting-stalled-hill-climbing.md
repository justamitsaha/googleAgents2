# Troubleshooting Stalled Hill Climbing

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Troubleshooting and common pitfalls`)
> **Lesson:** 25 — Troubleshooting stalled hill climbing

## Purpose of This Document

Every hill-climbing project eventually hits a plateau where candidate changes produce flat, contradictory, or noisy evaluation scores. Continuing to tweak prompts or swap parameters during a stall wastes compute and engineering time—usually because **the measurement instrument itself is broken**, **too many coupled components are muddying the signal**, or **you are chasing diminishing returns past the 80/20 sweet spot**. This guide walks through a systematic diagnostic sequence to unstick stalled hill climbing—and explains how to recognize and document when it is time to pivot or stop.

---

## What This Document Covers

1. **Verifying Measurement Before the Agent:** Checking autorater rubric consistency via **human agreement studies** and auditing evaluation dataset quality so noise does not cap performance.
2. **Diagnostic Isolation & System Decomposition:** Narrowing scope to a single isolated skill, prompt, or **D.U.M.B.** tool when coupled changes blur attribution.
3. **Experiment Velocity & the 80/20 Rule:** Favoring rapid, cheap failure over slow exhaustive runs, and moving to the next bottleneck once marginal gains level off.
4. **Knowing When to Stop or Pivot:** Treating diminishing returns as an actionable signal and documenting four essentials when closing out a climb.
5. **Bridging to `agents-cli` (`google-agents-cli-eval`):** Applying the 2–3 round stall stop, 4-bucket failure triage, trace re-grading consistency checks, and oracle sanity tests.
6. **Applying These Principles From Scratch in Any New Project:** Concrete guardrails to catch bad rubrics, dataset rot, and dead-end loops early.

---

## 1. Suspect Measurement First: Revisiting Rubrics and Data

When scores stall or bounce unpredictably from run to run, **audit your measurement instrument before editing the agent again**. Flawed rubrics and noisy datasets routinely masquerade as model failures.

```mermaid
flowchart TD
    Stall["Hill Climbing Stalls\n(No Net Gains Across Rounds)"] --> Q1{"Do Isolated Human Annotators\nScore the Rubric Consistently?"}
    Q1 -- "No" --> FixR["Clarify & Fix Rubric\nBefore Testing Agent Further"]
    Q1 -- "Yes" --> Q2{"Is Evaluation Dataset\nClean & Task-Aligned?"}
    Q2 -- "No" --> FixD["Clean Dataset Errors\n& Ambiguous Ground Truths"]
    Q2 -- "Yes" --> Iso["Narrow Scope & Decompose\n(Isolate 1 Skill/Prompt/D.U.M.B. Tool)"]
    Iso --> Q3{"Is This Component\nStill Worth Climbing (80/20)?"}
    Q3 -- "Yes" --> Climb["Run Fast Single-Change\nExperiments on Steepest Bottleneck"]
    Q3 -- "No (Diminishing Returns /\nUnreachable Bar)" --> Stop["Stop & Document Pivot\n(Eval Plan, Results, Blockers, Next Ideas)"]
```

### Step A: Check Rubric Consistency via Human Agreement Studies
If any metric depends on a subjective rubric or LLM autorater, test whether ambiguity inside the rubric itself is generating noise:
- Have **multiple human annotators grade the exact same outputs independently (in isolation)** using your rubric, and check how closely their scores agree.
- **Garbage in, garbage out:** If skilled human reviewers working in isolation cannot apply a rubric consistently, a foundation-model autorater cannot apply it consistently either. Fix vague criteria, conflicting rules, and edge-case scoring definitions before running another round.

### Step B: Audit Dataset Quality
Dataset mistakes impose a hard **ceiling on measurable quality**—no agent edit can reliably climb past mislabeled reference answers, ambiguous user prompts, or out-of-scope examples. Clean and align evaluation cases whenever human agreement passes yet scores remain erratic.

**Diagnostic order:** Check rubric consistency -> fix rubric if noisy -> audit dataset quality -> clean data if flawed -> *only then* investigate agent architecture, prompts, and tools.

---

## 2. Diagnostic Isolation and System Decomposition

If your rubric and dataset are solid yet edits still fail to register cleanly, the culprit is often **blurred attribution caused by too many moving parts**. When everything in a monolithic agent interacts at once, you cannot tell whether a score shift came from your intended fix or a side effect elsewhere.

- **Narrow the scope:** Decompose the system so you test and hill climb **a single isolated skill, prompt, or tool** rather than evaluating one giant coupled agent end-to-end on every hypothesis.
- **Re-audit tools against D.U.M.B.:** Revisit every attached tool against **Descriptive, Uniform, Minimal, and Basic**—sloppy or overlapping tool schemas are one of the most common sources of noisy failure signals.
- **Isolate one issue via trajectories:** Let trajectory RCA pinpoint the single highest-impact bottleneck and adjust **one change at a time**.

---

## 3. Experiment Velocity and the 80/20 Rule

During hill climbing, **how fast you run controlled experiments matters as much as how clever each hypothesis is**:

- **Prioritize rapid failure over exhaustive perfection:** Design small, sharp experiments that fail or succeed quickly so learning compounds cheaply.
- **Apply the 80/20 hill-climbing rule:** A handful of key bottlenecks drive the majority of metric improvement. Once scores on one component begin flattening out, **stop burning cycles squeezing tiny decimal gains** out of an already strong piece—shift immediately to the next bottleneck where the slope is steeper.

---

## 4. The Most Important Lesson: Knowing When to Stop or Pivot

Persistence on a hill that structurally cannot reach the target bar is not rigor—it is wasted effort. **Failing fast and deciding deliberately to stop or pivot is a critical engineering skill.** Diminishing returns are a diagnostic signal telling you to redirect focus elsewhere.

When closing out a stalled climb or launching a pivot, document four essential artifacts so previous experiments remain reusable institutional knowledge:
1. **Details of your evaluation plan** (metrics, weights, datasets, and rubrics used)
2. **Results of executed hill climbing experiments** (what changed, baseline vs. delta, kept vs. reverted)
3. **Specific blockers encountered and *why* they occurred** (model limits, unfixable upstream dependencies, ambiguous targets)
4. **Concrete ideas for pivots** (redesigning UX/HITL gates, restructuring system dependencies, or narrowing scope)

*The end of one hill climb is the starting point of the next.*

---

## 5. Bridging Stall Troubleshooting to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` workflow (`google-agents-cli-eval/references/hillclimb.md`) builds explicit stall-prevention checks straight into the CLI process:

- **Automatic 2–3 round stop rule (`On a stall`):** After **2 to 3 rounds with no kept change**, stop editing the agent immediately and classify every remaining `train` failure into one of four buckets:
  1. **Agent bug** (agent is genuinely wrong -> decompose and climb on)
  2. **Ambiguous case** (input lacks detail the grader expects -> clarify/rewrite case with user agreement)
  3. **Broken grader** (metric penalizes good answers or rewards bad ones -> fix rubric/metric)
  4. **Harness or infra error** (timeouts, quotas, dropped cases shown by `Inference summary: N/M succeeded`)
- **Testing judge consistency directly:** Re-grade the exact same saved traces twice using `agents-cli eval grade --traces <traces file>` and count how many cases flip score—isolating judge noise from agent non-determinism without re-running inference.
- **Stronger-model sanity check:** Temporarily test a stronger model or higher thinking budget on the stalled cases; if it does *not* score higher, you immediately confirm the problem lies in the **grader** or **ambiguous dataset cases** rather than agent capability (revert afterward).
- **Recognizing ceilings & noise ties (`Finish`):** Watch for saturated datasets (nearly all cases at max score -> add harder cases or switch to a cost/latency goal) and recommend keeping the baseline when test improvements fall inside run-to-run noise.

---

## 6. Applying These Principles From Scratch in Any New Project

Build stall immunity into a new agent project before launching your optimization loop:

1. **Run a Quick Inter-Annotator Check on Specs & Rubrics Before Round 1:**
   - Have two engineers independently grade 10–15 baseline outputs against your SDD / Gherkin (`Given / When / Then`) rubric before automating LLM judges; fix every discrepancy immediately.
2. **Enforce a Hard "Stop & Triage" Rule in Your Experiment Log:**
   - Add a standing rule: *"After 3 consecutive reverted rounds, freeze agent edits and run a dataset/grader/infra audit before testing another prompt or model hypothesis."*
3. **Keep Components Modular for Isolated Ablation:**
   - Isolate tools (`tools.py`), individual `Workflow` stages, and prompt instructions so any stalled end-to-end experiment can be narrowed to a standalone sub-component check in minutes.
4. **Separate Offline Contract Suites From Subjective Evals:**
   - Cover deterministic data integrity, schema checks, and harness invariants with fast offline `unittest` tests so infra/data regressions never masquerade as stalled LLM hill climbing.
