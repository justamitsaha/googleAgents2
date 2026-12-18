# Optimize the Agent and Verify the Fix

## Purpose of This Document

Diagnosing a Failure Cluster only identifies *what* went wrong—the Quality Flywheel closes only when you change the agent and **prove with data** that the cluster shrank without silently breaking anything else. This guide explains **what agent optimization modifies** (system instructions, not model weights), **where optimization runs** (SDK and ADK tooling—no Console launch button), why **re-running the exact same evaluation suite across all metrics** is mandatory for valid before-and-after proof, and how **hill-climbing dynamics and holdout splits** prevent overfitting.

## What This Document Covers

1. **Running Optimization: Instructions Over Weights & SDK/ADK Execution:** What the optimizer updates and why Console vs. SDK/ADK roles split cleanly.
2. **Closing the Quality Flywheel Lap:** The five-step loop from evaluation and Failure Clusters through instruction refinement and verification.
3. **Verification Rules: Same Test Suite + All Metrics Together:** Avoiding apples-to-oranges comparisons and hidden cross-metric regressions.
4. **Hill-Climbing Risks & Safeguards (`google-agents-cli-eval`):** Treating every lap as a hypothesis, isolating judge noise, using held-out splits, and preventing leakage.
5. **Applying These Principles From Scratch in Any New Project:** Practical steps to run disciplined, regression-proof optimization cycles in any agent codebase.

---

## 1. Optimization: What It Changes & Where It Runs

Unlike offline model fine-tuning, agent optimization targets the **instruction layer** rather than neural model weights:

- **One systemic fix per cluster:** Refining a missing boundary, ordering constraint, or clarification rule inside the agent's system instructions often resolves every scenario inside a Failure Cluster in a single iteration.
- **No Console launch page:** You do **not** run optimization from a Console button. The Console's role is purely **diagnostic**—opening a failing evaluation run to pick the weak metrics and failing test cases. Actual optimization runs programmatically via the **Gemini SDK** or **ADK tooling** (for example, `agents-cli eval optimize`, opt-in prompt optimization over a train/validation split).

---

## 2. The Five-Step Quality Flywheel Lap

A fix is *never* finished when you edit instructions—it is finished only when re-running the exact same suite confirms improvement:

1. **Run evaluation:** Grade the baseline agent over your seeded suite.
2. **Inspect results & Failure Clusters:** Identify the weakest summary metric and the semantic Failure Cluster behind it.
3. **Optimize the agent:** Refine system instructions (manually or via SDK/ADK optimizer) to address that cluster's root cause.
4. **Re-run the exact same evaluation:** Execute the **identical offline evaluation suite and Automatic Loss Analysis** over the updated agent—never swap in a new test suite mid-comparison, or before-and-after scores become invalid.
5. **Verify across ALL metrics:** Check that the targeted Failure Cluster shrank or disappeared and task-success rose **without** degrading sibling metrics (`Safety`, `Hallucination`, `Tool Use Quality`). If scores remain below bar or regress elsewhere, loop back and refine again.

```mermaid
flowchart TB
    Eval["1. Run Offline Evaluation\n(Seeded Suite + Held-Out Split)"] --> Clus["2. Inspect Failure Clusters\n(Console Diagnostics / Loss Analysis)"]
    Clus --> Check{"All Metrics Meet Bar\n& Clusters Clear?"}
    Check -->|"Yes"| Done["Verified Release Candidate"]
    Check -->|"No"| Opt["3. Optimize System Instructions\n(Gemini SDK / ADK Tooling — Not Weights)"]
    Opt --> Rerun["4. Re-Run EXACT Same Suite\n+ Issue Clustering"]
    Rerun --> Verify["5. Verify Before-and-After Delta:\nTarget Cluster Shrank + No Side Regressions\n+ Held-Out Suite Confirms No Overfit"]
    Verify -->|"Improved & Generalizes"| Eval
    Verify -->|"Stalled / Overfit / Regressed"| Revert["Revert or Refine Hypothesis"] --> Opt
```

---

## 3. Why Same Suite, All Metrics & Held-Out Splits Matter

Three common mistakes undermine optimization loops:

| Anti-Pattern | Why It Misleads | Discipline Required |
| :--- | :--- | :--- |
| **Changing the test suite between before and after runs** | Alters difficulty and case denominators, invalidating metric deltas. | Keep the exact same seeded suite fixed across before/after comparison runs. |
| **Tracking only the target metric** | A prompt fix that boosts `Agent Multi-Turn Task Success` can quietly inflate latency, break JSON schema, or hurt `Safety` / `Hallucination`. | Evaluate **every** configured metric together in one shared re-run. |
| **Hill climbing without holdout validation** | Every optimize lap is a **hill-climbing hypothesis** that can stall at a local optimum or **overfit** your iterated eval cases. | Hold back a separate test split (`holdout-dataset.json`) graded only after train scores rise beyond baseline noise; keep edits only if holdout improves too. |

---

## 4. Alignment with `agents-cli` Hillclimbing Workflows (`google-agents-cli-eval`)

When optimizing ADK Python agents locally with `agents-cli`:
- **Measure judge noise first:** Run `agents-cli eval run` `2–3` times on the unchanged baseline agent so you know the smallest score gain (`mean_score` delta) worth acting on.
- **Keep train vs. test isolated:** Iterate fixes against your training dataset while reserving held-out cases graded via `agents-cli eval generate --dataset <holdout>` + `agents-cli eval grade --traces <file>`, inspecting only aggregate `summary_metrics[].mean_score` on the holdout set.
- **Opt-in automated optimization (`agents-cli eval optimize`):** Pass a `train_dataset` plus a separate `validation_dataset` slice inside config (leaving the holdout test set untouched for final verification), and confirm every case meets thresholds after your final edit before calling deploy.

---

## 5. Applying These Principles From Scratch in Any New Project

To run trustworthy, non-overfitting optimization cycles in any new agent repository:

1. **Lock Your Benchmark Suite Before Editing Prompts:** Freeze your baseline eval cases (`train` + `holdout`) so before-and-after deltas always compare identical inputs.
2. **Drive Every Optimization From a Named Failure Cluster:** Use Console Failure Clusters or `agents-cli eval analyze` to pick one concrete root cause before editing instructions.
3. **Verify Every Metric Simultaneously on Re-Run:** Check task success, hallucination, safety, tool use, and token/latency impact together before accepting any prompt change.
4. **Enforce Zero Prompt Leakage:** Express fixes as general behavioral or tool-use rules—never paste dataset inputs, expected answers, or judge rationales into the agent's system instructions.
5. **Revert Automatically on Stalls or Holdout Drops:** Keep clean Git checkpoints per round and revert whenever gains stay within baseline judge noise or holdout scores regress.
