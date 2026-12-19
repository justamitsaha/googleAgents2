# Automating the Hill Climbing Process

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Using automated self-hill climbing`)
> **Lesson:** 20 — Automating the hill climbing process

## Purpose of This Document

Running the 8-step hill climbing loop manually gives teams fine-grained control, but human bandwidth limits how many hypotheses you can inspect, test, and verify per day. **Automated self-hill climbing** assigns an optimizer agent to run that same measure-diagnose-modify-verify cycle automatically across far more iterations. Yet speed cuts both ways: if your evaluation rubrics or dataset splits have blind spots, a relentless automated optimizer will exploit them faster than a human ever could. This guide explains the **eight-stage automated pipeline**, **why human-validated rubrics in Stage 2 govern everything downstream**, and the operational guardrails needed to keep automated climbing safe and generalizable.

---

## What This Document Covers

1. **The Eight-Stage Automated Pipeline:** Mapping trajectory collection, rubric calibration, the inner evaluate-diagnose-modify loop, and deployment back to classic hill climbing.
2. **Why Stage 2 Makes or Breaks Automation:** Validating autorater rubrics against human judgment before launching autonomous iterations.
3. **Advantages vs. Risks:** Balancing **Speed**, **Systematic search**, and **Surprise** against **Unpredictable cost**, **Suboptimal decisions**, **Benchmark overfitting**, and **Human governance**.
4. **Bridging to `agents-cli` (`google-agents-cli-eval`):** Upfront spend/scope contracts, baseline noise calibration, opt-in `eval optimize` (GEPA), and automatic stall stops.
5. **Applying These Principles From Scratch in Any New Project:** Practical guardrails—budgets, holdout protection, diff audits, and offline unit gates—before automating optimization.

---

## 1. The Automated Hill Climbing Pipeline

Automated hill climbing applies the exact same optimization loop you run manually, except **an optimization agent conducts the inner cycle**:

```mermaid
flowchart TD
    S1["1. Collect Agent Trajectories\n(Simulation or Production)"] --> S2["2. Build & Validate Autorater Rubrics\n(Final Quality + Trajectory RCA)"]
    S2 --> GateH{"Human Calibration\nPassed?"}
    GateH -- "No" --> S2
    GateH -- "Yes" --> S3["3. Evaluate Performance\n(Run Autoraters)"]
    S3 --> S4["4. Analyze Results\n(Identify Dominant Root Causes)"]
    S4 --> S5["5. Generate Hypotheses\n(Target Common Root Causes)"]
    S5 --> S6["6. Modify Target Agent\n(Prompts, Tool Descriptions, or Structure)"]
    S6 --> S7{"7. Goal Met or\nBudget Reached?"}
    S7 -- "No (Iterate)" --> S3
    S7 -- "Yes" --> Holdout{"Clean Holdout\nValidation Passed?"}
    Holdout -- "Yes" --> S8["8. Deploy & Monitor\nOptimized Agent"]
    Holdout -- "No (Overfit)" --> S2
```

### How the Eight Stages Map to Manual Hill Climbing
- **Setup & Instrumentation (Stages 1–2):** Collecting trajectories (from simulation or live traffic) and building **autorater rubrics** for both final answer quality and intermediate trajectory RCA form your evaluation plan and baseline.
- **Inner Optimization Loop (Stages 3–7):** Evaluating performance -> analyzing dominant failure root causes -> generating targeted hypotheses -> editing prompts, tool descriptions, or agent structure -> looping back to Stage 3 replaces manual human iteration—running far more controlled rounds than a developer could perform by hand.
- **Production Release (Stage 8):** Promoting and monitoring the verified agent once goals hold outside the optimization loop.

### Why Stage 2 Makes or Breaks the Pipeline
In automated hill climbing, **autoraters serve as the loop's measuring instrument**. Because the optimizer agent cannot tell whether a rubric aligns with real user value, **any flaw in Stage 2's rubric points the entire autonomous loop in the wrong direction**. Always calibrate and validate autorater rubrics against human judgment *before* allowing autonomous iterations to run.

---

## 2. Advantages and Risks of Automated Hill Climbing

Automated hill climbing delivers significant leverage—but it is never a hands-off free win:

| Dimension | Category | Concrete Impact |
| :--- | :--- | :--- |
| **Advantages** | **Speed** | Executes evaluation, diagnosis, hypothesis generation, and revision loops dramatically faster than human engineers. |
| **Advantages** | **Systematic search** | Explores configuration variations methodically rather than stopping after the first intuition that feels plausible. |
| **Advantages** | **Surprise** | Surfaces non-obvious prompt, tool, or structural improvements that human engineers might overlook. |
| **Risks** | **Unpredictable cost** | Unknown total iteration counts—and variable reasoning/grading cost per iteration—make total token spend hard to estimate upfront. |
| **Risks** | **Suboptimal decisions** | Reasoning mistakes by the hill-climbing agent itself can send edits down unproductive paths unless bounded. |
| **Risks** | **Benchmark overfitting** | The optimizer aggressively tailors the agent to training cases and rubric quirks, raising benchmark scores without improving unseen real-world performance. |
| **Risks** | **Human governance** | Faster iteration demands *more*—not less—continuous human review, supervision, and change audits. |

### The Core Takeaway: Speed Demands Stronger Guardrails
An automated optimizer is relentless about maximizing the number you hand it. If a rubric rewards verbosity or a narrow dataset omits real edge cases, the optimizer will exploit that loophole systematically. **Maintain a clean, untouched holdout dataset**—never inspected by the optimizer agent—just as you would in any automated optimization workflow.

---

## 3. Bridging Automated Hill Climbing to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` hill-climbing specification (`google-agents-cli-eval/references/hillclimb.md`) translates these risks directly into mandatory operational safeguards:

- **Upfront scope & spend contract (`Set the goal and scope`):** Before Round 1, agree explicitly with the developer/user on the metric target, minimum actionable delta (e.g., `+0.05` `mean_score`), permitted edit surfaces (leaving model changes gated on explicit user approval), and expected spend (`cases × runs`).
- **Calibrating baseline & judge noise before climbing:** Run 2–3 baseline passes on `train` (and regrade traces twice with `agents-cli eval grade --traces ...` when checking judge consistency) so the automated loop never chases random variance.
- **Strictly isolated holdout validation:** Inspect `artifacts/grade_results/` trajectories and explanations *only* on `train`; read only `summary_metrics[].mean_score` from held-out `test/` runs, reverting immediately whenever `train` improves without matching `test` gains.
- **Bounded rounds & automatic stall triage (`On a stall`):** Stop editing automatically after 2–3 consecutive unkept rounds and classify remaining failures (**Agent bug**, **Ambiguous case**, **Broken grader**, **Harness/infra error**) for human review rather than burning unbounded tokens.
- **Opt-in automated prompt search (`eval optimize`):** `agents-cli eval optimize` (GEPA) is explicitly **opt-in** and takes separate `train_dataset` and `validation_dataset` splits from `train`, keeping `holdout` completely isolated until final grading.

---

## 4. Applying These Principles From Scratch in Any New Project

Before enabling any automated self-hill climbing loop on a new agent repository, lock down these five safeguards:

1. **Human-Calibrate Rubrics First (Against SDD / Gherkin Specs):**
   - Ground autorater criteria directly in explicit `Given / When / Then` behavioral specifications and verify high agreement with human spot grading on a calibration sample before turning on automated iteration.
2. **Enforce Hard Budget & Round Caps:**
   - Set an explicit maximum iteration count, per-run token budget, and automatic stop trigger after consecutive non-improving rounds so **Unpredictable cost** cannot spiral silently.
3. **Lock Holdout Data Outside Optimizer Read Paths:**
   - Store held-out test datasets and reference answers outside directories readable by the optimizer or target agent (`No leakage`), checking holdout only once at the end of a bounded optimization cycle.
4. **Require Human Diff Review Before Promotion (Human Governance):**
   - Treat automated optimizer edits like automated pull requests: audit diffs for prompt hacks, hardcoded edge-case hints, or removed safety rules before merging.
5. **Gate Every Candidate Edit With Offline Deterministic Checks:**
   - Run offline `unittest` schema, tool-contract, and workflow invariant suites on every optimizer-proposed patch before launching live LLM grading—rejecting structurally broken edits at near-zero cost.
