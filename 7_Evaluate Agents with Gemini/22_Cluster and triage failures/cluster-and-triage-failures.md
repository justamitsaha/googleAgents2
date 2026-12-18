# Cluster and Triage Failures

## Purpose of This Document

Reading failing evaluation cases one at a time does not scale once an agent run produces dozens of bad turns—many individual failures share the exact same underlying mistake, such as ignoring a system constraint or calling a tool with missing parameters. This guide explains **why Automatic Loss Analysis groups failures into semantic clusters**, how to inspect them in the console (**Failure Clusters**) or generate them programmatically (`client.evals.generate_loss_clusters`), why you should **start triage from the lowest-scoring summary metric rather than the largest cluster**, and how to backtrack from a cluster down to the exact failing turn in a trace.

## What This Document Covers

1. **Automatic Loss Analysis: Clustering Failures Into Systemic Root Causes:** Turning raw rubric `Pass`/`Fail` signals into actionable **Failure Clusters**.
2. **Where Loss Clusters Run (Console Report vs. SDK & `agents-cli eval analyze`):** Automatic console generation, clean-run behavior, and on-demand SDK calls (`client.evals.generate_loss_clusters`).
3. **Prioritizing & Backtracking a Cluster to the Root Turn:** Walking systematically from the weakest summary metric through per-case rationales down to the offending trace turn.
4. **Applying These Principles From Scratch in Any New Project:** Connecting semantic clustering to disciplined hillclimbing (`train`/`holdout` splits and zero data leakage).

---

## 1. Why Clustering Works: Fix Root Causes Instead of Symptoms

When rubric-based metrics evaluate hundreds of conversations, treating every failing case as an isolated bug leads to whack-a-mole prompt edits. **Automatic Loss Analysis** inspects the `Pass` and `Fail` signals across rubric evaluations, classifies recurring defects into predefined **loss patterns**, and groups related failures into **Failure Clusters**.

Each cluster acts as a single unit of engineering work carrying four pieces of context:
- **Category:** High-level defect family *(for example, `Instruction Following` or `Tool Calling`)*—so you immediately know the behavioral class before opening a single case.
- **Loss pattern:** The recurring failure mode shared across that cluster.
- **Example scenarios:** Representative eval cases exhibiting the defect.
- **Rationale:** Explanation summarizing *why* the grouped scenarios failed.

---

## 2. Running Automatic Loss Analysis (Console vs. SDK)

| Interface | How It Runs | Output Behavior |
| :--- | :--- | :--- |
| **Gemini Evaluation Console** | Runs **automatically** as part of evaluation execution—no separate job step required. | Displays a **Failure Clusters** section on the completed run report. If no recurring failure patterns are detected, **no clusters appear** on a clean run. |
| **Gemini Platform SDK** | Triggered on demand via **`client.evals.generate_loss_clusters`**. | Generates semantic **loss clusters** programmatically over evaluation results for automation or reporting pipelines. |
| **Local `agents-cli` Workflow** | Run `agents-cli eval analyze` against a local evaluation result file. | Clusters recurring failures across `multi_turn_task_success` and `multi_turn_tool_use_quality` traces. |

---

## 3. Backtrack a Cluster to Its Failing Root Turn

A failure cluster tells you **what** kind of mistake keeps repeating, yet you still must pinpoint **where** in a conversation it first started. Follow this strict four-step triage order:

1. **Start at Summary Metrics (Weakest Score First):** Look at the lowest-scoring **summary metric** rather than simply picking the cluster with the largest count—fixing the weakest core metric resolves the highest-impact quality bottleneck first.
2. **Select the Matching Cluster Category:** Read the cluster's category (`Instruction Following`, `Tool Calling`, etc.), loss pattern, and grouped rationale.
3. **Drill Into Per-Case Verdicts:** Open an example failing case from the cluster. Each failing case preserves its **failure category**, alongside its individual rubric `Pass` / `Fail` verdicts and natural-language rationale.
4. **Trace Back to the Root Turn:** Open the trace alongside the rationale to view the ordered sequence of model inputs, tool calls, and responses, then backtrack past downstream effects to the **root turn** where the agent first diverged.

```mermaid
flowchart TB
    Sum["1. Summary Metrics\nPick Lowest-Scoring Metric First\n(Not Just Largest Cluster)"] --> Clus["2. Failure Clusters / Loss Clusters\n(Automatic in Console OR client.evals.generate_loss_clusters)\nCategory + Loss Pattern + Rationale"]
    Clus --> CheckClean{"Recurring Pattern Found?"}
    CheckClean -->|"No (Clean Run)"| Done["Zero Clusters Shown"]
    CheckClean -->|"Yes"| Case["3. Per-Case Results\nPreserves Failure Category\n+ Rubric Pass/Fail & Rationale"]
    Case --> Trace["4. Full Trace Inspection\nOrdered Inputs, Tool Calls & Responses"]
    Trace --> Root["Backtrack to Root Turn\nApply One Targeted Architectural/Instruction Fix"]
```

---

## 4. Applying These Principles From Scratch in Any New Project

To turn evaluation failures into fast, disciplined quality gains (`hillclimb`) in any new project:

1. **Group Failures Before Editing Prompts:** Run semantic loss clustering (`client.evals.generate_loss_clusters` or `agents-cli eval analyze`) before changing agent instructions so every edit targets a verified recurring pattern rather than guesswork.
2. **Rank Fixes by Lowest Gating Metric First:** Target the metric dragging pass rates or safety gates down most rather than optimizing high-count, low-severity formatting issues.
3. **Always Preserve Traceability From Cluster -> Case -> Turn:** Ensure your evaluation schema preserves cluster category labels on individual case records and links directly to the underlying turn trace.
4. **Prevent Prompt Leakage During Hillclimbing:** Fix recurring cluster causes in general behavioral terms (clearer rules, tighter tool schemas/descriptions)—never paste eval inputs, rubrics, or judge rationales directly into agent prompts.
5. **Validate Cluster Fixes Against a Holdout Split:** Measure baseline judge noise first, iterate fixes on a training split targeting one cluster at a time, and keep the change only when a held-back evaluation dataset improves cleanly beyond noise without regressions.
