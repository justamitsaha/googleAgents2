# Diagnosing Issues With Trajectories

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Applying the hill climbing toolbox and trajectories`)
> **Lesson:** 6 — Diagnosing issues with trajectories

## Purpose of This Document

Evaluating only an agent's final output tells you *whether* an answer passed or failed, not *where* in a multi-step reasoning chain the system broke down—nor whether a "passing" answer burned redundant tool calls to get there. This guide explains how to reconstruct and read **trajectories** from runtime traces, perform **Root Cause Analysis (RCA)** without being fooled by self-corrections, map trajectory failures back to the six-layer toolbox, understand the narrow role of **golden paths**, and scale diagnosis from individual debugging traces to thousands of production runs.

---

## What This Document Covers

1. **Trajectories vs. Traces & Outcome vs. Trajectory Evaluation:** Why the execution path—not just the final output—is your primary diagnostic instrument, and the three common ways traces are captured.
2. **Root Cause Analysis (RCA) & Failure Classification:** Finding the *first unrecovered error* in chronological execution and mapping failure patterns to the right architectural layer.
3. **Ground Truth Trajectories (Golden Paths):** The four path-matching modes (`Exact match`, `In-order match`, `Any-order match`, `Single-use check`) and why rigid golden paths fail as holistic agent evaluators.
4. **Prioritizing Trajectory Triage:** Balancing **Primary priority (functional correctness)** on failed outcomes against **Secondary priority (efficiency and stability)** on wasteful passes.
5. **Holistic Trajectory Metrics & Autoraters:** Combining **Offline (batch evaluations)** and **Online (production monitoring)** signals with human-calibrated model-based categorization and clustering.
6. **Bridging Trajectory Diagnosis to `agents-cli`:** Connecting trajectory traces, stall triage, and zero-leakage discipline to `google-agents-cli-eval`.
7. **Applying These Principles From Scratch in Any New Project:** Practical steps to instrument traces, scope golden checks safely, and automate offline trajectory verification.

---

## 1. The Trajectory as Your Primary Diagnostic

A **trajectory** is the ordered sequence of events occurring between a system input and its final output: every reasoning turn, tool call, argument, observation, state transition, and agent handoff along the way.

### Trajectory vs. Trace
Although teams often use the words interchangeably, keeping the distinction clear helps separate **data collection** from **diagnostic analysis**:
- **Trace (Telemetry Artifact):** The raw execution record captured by runtime instrumentation.
- **Trajectory (Conceptual Path):** The chronological chain of thoughts, actions, and state changes you reconstruct from that trace to understand *how* the agent behaved.

To inspect trajectories, you first capture traces using three common approaches:
1. **Framework interception:** The agent framework automatically logs each model step, tool call, result, and observation during execution.
2. **Open tracking standards:** Standards such as **OpenTelemetry** define a uniform span/trace schema so execution paths can be visualized across heterogeneous components.
3. **Logging platforms:** Observability backends collect, store, index, and render traces for interactive investigation and alerting.

### Outcome Evaluation vs. Trajectory Evaluation
Why can't final-answer grading drive hill climbing on its own?

| Evaluation Mode | What It Checks | Diagnostic Blind Spots |
| :--- | :--- | :--- |
| **Outcome evaluation** | Only the final response or artifact (e.g., did generated code pass unit tests?). | Cannot tell whether step 1 or step 5 caused a failure; completely misses errors the agent recovered from; hides wasted turns or duplicate tool calls inside passing runs. |
| **Trajectory evaluation** | Every intermediate turn, tool invocation, observation, and handoff leading to the answer. | Requires structured traces and careful RCA on long horizons, but pinpoints *exactly* which step failed, at *which layer*, and *why*. |

In short, trajectory evaluation turns a vague `"it failed"` into an actionable diagnosis: **"Step 5 failed, at layer X, for mechanism Y"**—plugging directly into Step 3 (*Analyze failure patterns*) and Step 4 (*Formulate hypotheses*) of the 8-step hill climbing loop.

---

## 2. Root Cause Analysis (RCA) and Failure Classification

When an agent trajectory ends in a bad answer, **later steps are usually contaminated by earlier mistakes**: once reasoning enters a broken state, every subsequent turn builds on corrupted assumptions. Fixing a late symptom leaves the real defect intact.

### Finding the First Error That Stuck
To perform **Root Cause Analysis (RCA)** accurately:
1. Read the trajectory **chronologically from step 1 forward** rather than starting at the wrong final answer.
2. Identify every step that went off track.
3. Distinguish between errors the agent **self-corrected** and the **first off-track step it could not recover from**.

```mermaid
flowchart TD
    S1["Step 1 (Reason)\nPlan how to answer request"] --> S2["Step 2 (Tool Call)\nSearch with malformed query -> Error"]
    S2 --> S3["Step 3 (Reason)\nNotice error & fix query"]
    S3 --> S4["Step 4 (Tool Call)\nSearch with corrected query -> Valid results"]
    S4 --> S5["Step 5 (Reason)\nMisinterpret valid results -> Wrong conclusion"]
    S5 --> S6["Step 6 (Tool Call)\nAct on wrong conclusion (Contaminated)"]

    S2 -. "Recovered at Steps 3-4\n(NOT Root Cause)" .- S3
    S5 -. "First Unrecovered Error\n(ROOT CAUSE: Reasoning Failure)" .- S6
```

Look closely at Step 2 versus Step 5 in that example:
- Step 2 fails *first*, but the agent notices the error and fixes its query at Steps 3–4—so Step 2 is **not** the root cause of the wrong final action.
- Step 5 misinterprets valid search results, tainting Step 6 and the final output. **You are not hunting for the first error chronologically; you are hunting for the first error that stuck.**

*(For long-horizon tasks spanning dozens or hundreds of steps, manual reading is slow and error-prone—use dedicated trajectory analysis tooling or prompt a foundation model to pinpoint the first unrecovered failure step.)*

### Failure Taxonomy: Connecting Symptoms to Layers
Once RCA isolates the root-cause step, classify it so you know **which of the six toolbox layers to investigate first**:

| Failure Type | What It Looks Like in the Trajectory | First Layer to Investigate |
| :--- | :--- | :--- |
| **Reasoning hallucination** | Logical leaps or conclusions unsupported by context or tool observations. | **Model or prompt** (Layer 1 / Layer 2) |
| **Tool or skill misuse** | Wrong tool/skill chosen, malformed/missing arguments, or misinterpreted tool outputs. | **Tool and skill** (Layer 3) |
| **Loops and stagnation** | Repeating identical actions or getting stuck on repeated tool errors with no progress. | **Agent design** or **framework and context** (Layer 5 / Layer 4) |
| **Suboptimal planning** | Redundant, inefficient, or misordered steps incapable of reaching a valid solution. | **Agent design** or **model** (Layer 5 / Layer 1) |

Classification bridges observation to hypothesis: it turns *"Step 5 broke"* into *"Investigate the Model/Prompt layer because the agent misinterpreted valid tool output."*

---

## 3. Ground Truth Trajectories (Golden Paths)

A **ground truth trajectory** (often called a **golden path**) is a predefined, step-by-step reference sequence of thoughts, actions, and tool calls expected for a specific input. When verified by human annotators, golden paths serve as clear deterministic assertions.

### Four Path-Matching Metrics
Evaluators compare an agent's actual trajectory against a golden path using four increasingly flexible matching rules:

| Path-Matching Metric | Rule Enforced | Best Used When |
| :--- | :--- | :--- |
| **Exact match** | Generated steps must match the reference path step-for-step with no extras. | Strict, single-path deterministic workflows or contract tests. |
| **In-order match** | Required key steps must appear in the right relative sequence; optional intermediate steps are ignored. | Multi-step workflows where order matters (e.g., verify before write) but extra helper lookups are harmless. |
| **Any-order match** | All essential tools must be called regardless of sequence. | Parallel/independent information gathering where order doesn't affect correctness. |
| **Single-use check** | A specified tool must be invoked at most/exactly once. | Preventing redundant, costly, or side-effect-heavy duplicate API calls. |

### Strengths vs. Weaknesses of Golden Paths
- **Strengths:** Fast, deterministic verification; ideal for **unit-testing tool execution**, **regression-testing tool schemas and parameter parsing**, validating simple agents with one canonical solution path, or enforcing **critical non-negotiable steps** (e.g., requiring an authorization check before a mutation).
- **Weaknesses:** Extremely **fragile**. Even a harmless prompt phrasing improvement or tool update can change step order or phrasing and fail an exact golden match, producing **false negatives** that penalize valid alternative solutions.

**Guiding rule:** Use golden paths as narrow deterministic regression guards—**never** as your sole evaluation of holistic agent planning or multi-path tasks, and never let rigid golden paths steer broad hill climbing on their own.

---

## 4. Prioritizing Analysis: Failed vs. Successful Trajectories

With limited engineering time, triage trajectories systematically using a two-dimensional priority matrix combining **final outcome** and **trajectory quality**:

| Outcome | Trajectory Looks Fine | Trajectory Looks Poor |
| :--- | :--- | :--- |
| **Incorrect** | **Primary priority** *(functional correctness)* | **Primary priority** *(functional correctness)* |
| **Correct** | **No action needed** | **Secondary priority** *(efficiency & stability)* |

- **Primary priority (functional correctness):** Investigate failed outcomes first because fixing them directly lifts core quality metrics.
- **Secondary priority (efficiency and stability):** Inspect *passing* runs that display poor trajectories—high latency, repeated steps, bloated reasoning, or recovered errors. Even though the final answer survived, every unnecessary step burns tokens and wall-clock time on every request. At low prototype traffic that waste looks harmless; at production scale it multiplies into major cost and latency debt.

---

## 5. Scaling From One Trace to Thousands: Holistic Metrics & Autoraters

Single-trajectory RCA explains individual bugs, whereas **aggregate trajectory metrics** uncover systemic patterns across hundreds or thousands of runs.

### Two Collection Environments
1. **Offline (batch evaluations):** Run curated test datasets and simulated scenarios in a sandbox to compute distributions such as average step counts, token consumption, and tool invocation ratios before release.
2. **Online (production monitoring):** Track live traffic latencies, error rates, and behavioral anomalies to detect real-world data drift, novel user intents, and shifting upstream dependencies.

### Common Whole-Trajectory Signals

| Aggregate Signal | Likely Diagnosis | Candidate Hill Climbing Interventions |
| :--- | :--- | :--- |
| **High step or turn count** | Looping, repeated actions, or unnecessary intermediate hops. | Streamline process instructions, decompose tasks into focused subagents, or improve error recovery/self-correction guidance. |
| **High tool error rate** | Invalid tool parameters or downstream API failures. | Audit tool calls, clarify tool descriptions, simplify arguments/return payloads, or harden underlying tool code. |
| **Low plan adherence** | Agent loses track of its multi-step plan or early constraints. | Improve context management/pruning, check for drift, simplify agent control flows/subagent boundaries, or resolve conflicting rules. |

### Model-Based Trajectory Metrics at Scale
When deterministic rules cannot capture nuanced reasoning quality across thousands of diverse traces, **model-based trajectory metrics** use **autoraters** (especially with **adaptive rubrics**) to score reasoning coherence and tool selection quality automatically—provided you **calibrate autorater scores against human judgment** so metrics stay trustworthy.

Two high-leverage autorater techniques turn raw traces into a prioritized hill-climbing backlog:
- **Failure categorization:** Automatically bucket failed trajectories into a standard taxonomy, revealing whether one faulty tool, subagent, or external dependency drives a disproportionate share of errors.
- **Automated issue clustering:** Group seemingly unrelated failed traces by underlying symptom/pattern so high-impact systemic root causes stand out immediately.

---

## 6. Bridging Trajectory Diagnosis to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` hill-climbing workflow (`google-agents-cli-eval/references/hillclimb.md`) puts these exact trajectory concepts into practice while protecting dataset integrity:

- **Inspecting stored `train` trajectories:** Each `agents-cli eval run` writes `artifacts/grade_results/results_<timestamp>.json`, pairing judge `explanation` fields with the full recorded sequence of turns and tool calls inside `evaluation_dataset[0].eval_cases[].agent_data`. Always perform trajectory RCA strictly on `train` results—read only `summary_metrics[].mean_score` from held-out `test/` runs so holdout cases stay uncontaminated.
- **Preventing silent dropped traces:** Check the `Inference summary: N/M succeeded` line during `eval run`; runs that dropped timed-out or failed sessions are not comparable to clean runs.
- **Isolating session state contamination:** Note that `eval generate` executes dataset cases under a single user ID, so watch traces for leftover session state, memory, or files written by earlier cases leaking answers into later ones.
- **Stall triage across 4 buckets:** When 2–3 rounds fail to improve `train` and `test`, inspect trajectories to classify remaining failures into **Agent bug** (keep climbing), **Ambiguous case** (clarify dataset case), **Broken grader** (fix metric/rubric), or **Harness/infra error** (fix timeouts/quotas/missing traces).
- **Applying secondary efficiency fixes:** Once quality hits threshold, use trajectory-derived token/turn evidence against `Cost or latency goal` levers (trimming tool schemas/outputs, merging tools always called together, lowering thinking budget, enabling prefix caching, or testing smaller models) across 3 fixed runs before keeping changes.

---

## 7. Applying These Principles From Scratch in Any New Project

Build trajectory-ready observability and diagnostic hygiene into a new agent project from the first milestone:

1. **Emit Structured Traces Before Tuning Prompts:**
   - Enable framework trace capture or OpenTelemetry spans from day one so every reasoning turn, tool argument, returned payload, and state mutation is persisted for post-mortem RCA.
2. **Adopt Spec-Driven Golden Guards—Not Rigid Holistic Paths:**
   - Express mandatory invariants (e.g., *"Must call auth-check before write"* or exact tool argument schemas) as Gherkin behavioral specs (`Given / When / Then`) and enforce them with narrow **In-order match** or **Single-use check** assertions—while grading open-ended multi-step planning with outcome + calibrated trajectory rubrics instead of brittle exact-match paths.
3. **Train Reviewers on "First Unrecovered Error" RCA:**
   - Never log a symptom from step 8 as the root cause without walking chronologically from step 1 and verifying whether earlier hiccups self-corrected cleanly.
4. **Budget Both Correctness and Efficiency Gates:**
   - Triage **Primary priority** functional failures before shipping, then run a dedicated **Secondary priority** pass over passing runs with abnormally high turns, duplicate tool calls, or recovered-error churn before scaling traffic.
5. **Run Offline Trajectory Invariants in CI:**
   - Validate trace schemas, mock tool error-recovery loops, and `Single-use check` / `In-order match` regression tests offline with zero live LLM calls on every code change, reserving live batch autoraters and online drift dashboards for systemic evaluation.
