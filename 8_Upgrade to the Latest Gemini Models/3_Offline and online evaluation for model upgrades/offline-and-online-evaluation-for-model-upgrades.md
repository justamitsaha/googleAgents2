# Offline and Online Evaluation for Model Upgrades

## Purpose of This Document

Passing an offline benchmark suite is necessary before touching live traffic, yet offline benchmarks are only a **directional signal**—they cannot guarantee how a newly upgraded foundation model performs under real user ambiguity, shifting traffic, and live organizational KPIs. This guide explains **how offline and online evaluations complement each other during model upgrades**, compares **A/B testing** against **invisible and visible shadow deployments**, and walks through the **five-step diagnostic loop** for closing representation gaps whenever a model passes offline tests yet fails in production.

## What This Document Covers

1. **Offline vs. Online Evaluation:** Contrasting scope, owners, outputs, cost, and statistical confidence across upgrade phases.
2. **Safe Online Transition Strategies (`A/B Testing` vs. `Shadow Mode`):** Selecting between traffic splits, invisible log-only SxS evaluation, and visible UAT SxS UIs.
3. **Resolving Diagnostic Gaps (`Passed Offline / Failed Online`):** Turning online regressions into anonymized offline regression cases via a five-step feedback loop.
4. **Alignment With `agents-cli` Workflows (`google-agents-cli-eval` & `google-agents-cli-observability`):** Keeping production-derived eval cases PII-safe, reproducible, and gated on both train and holdout splits.
5. **Applying These Principles From Scratch in Any New Project:** Practical blueprint for staged offline -> shadow/A/B -> diagnostic convergence rollouts.

---

## 1. Why Model Upgrades Need Both Offline and Online Evaluation

Always begin model upgrade validation **offline**: match or exceed the incumbent model's quality bar in isolation before exposing any real user to an unverified model. Even after passing offline checks, production verification remains essential because offline and online stages measure fundamentally different truths:

| Dimension | Offline Evaluations | Online Evaluations |
| :--- | :--- | :--- |
| **Environment & Data** | Isolated testing over historical logs or synthetic datasets. | Staging or live production connected to real user traffic. |
| **Cost, Speed & Safety** | Fast, inexpensive, and **zero user-facing risk**. | Carries user-facing risk (unless isolated in invisible shadow mode). |
| **Signal Strength** | **Directional indicator** (depends on dataset coverage—no statistical guarantee). | **High-confidence, statistically significant** measure of real production impact. |
| **Outputs Measured** | Model-level metrics (computable, autorater-based, annotator-based). | Organizational/user KPIs from explicit or implicit feedback (conversion, click-through rate, session length, retention). |
| **Team Ownership** | Data science and engineering teams. | Cross-functional **data science, engineering, DevOps, and SRE** teams. |

---

## 2. A/B Testing vs. Shadow Mode Deployments

When transitioning a candidate model from offline checks into live traffic, choose the online rollout mode that matches your UX sensitivity and measurement requirements:

### Option A: A/B Testing
Splits live traffic between a **Control group** (incumbent model) and a **Treatment group** (upgraded model) until enough user actions accumulate to verify parity or improvement.
- **Choose A/B testing when:** You operate high-volume **B2C** flows, need to measure downstream organizational KPIs (conversion, CTR, engagement), can tolerate bounded user-facing risk on a traffic slice, or cannot expose competing model outputs in the UI (examples: *retail conversational search, customer support agents, social media assistants*).

### Option B: Shadow Mode
Routes some or all live production queries to **both** the incumbent and candidate models in parallel without blindly replacing the primary response:
- **Invisible shadow mode *(log-only)*:** Saves candidate responses silently to a database beside production responses for later **side-by-side (SxS)** comparison by human annotators or autoraters. **Carries zero user risk and requires zero frontend UI edits.**
- **Visible shadow mode *(UAT SxS UI)*:** Displays both models' outputs to selected internal testers or User Acceptance Testing (UAT) cohorts to gather direct live preference feedback (requires frontend UI support). Both shadow modes can run at the same time.
- **Choose shadow mode when:** Experience consistency is mission-critical and bad responses carry severe business risk (examples: *talk2doc apps, knowledge-work copilots, coding assistants, marketing/merchandising generators, risk and fraud workflows*).

---

## 3. Resolving a Diagnostic Gap (`Passed Offline / Failed Online`)

Sometimes a candidate model passes every offline test cleanly yet disappoints in shadow or A/B metrics. Rather than abandoning the upgrade, treat that discrepancy as a **diagnostic gap**: your offline dataset fails to reflect real production queries, phrasings, or edge behaviors.

Close the gap systematically with five repeatable steps:

1. **Identify the discrepancy:** Compare failing production logs against existing offline eval cases to pinpoint missing intents, phrasings, or user behaviors.
2. **Update the dataset:** Extract those missed production examples (anonymizing and stripping PII/secrets) into your offline dataset.
3. **Re-run offline evaluation:** Verify the updated offline suite now reproduces the failures observed online.
4. **Optimize (Hill Climb):** Refine system instructions, prompts, or tool schemas offline until both legacy cases and newly captured production edge cases pass.
5. **Re-evaluate online:** Repeat shadow or A/B deployment to confirm live metrics recover.

```mermaid
flowchart TB
    Off["1. Offline Evaluation Gate\n(Historical Logs + Synthetic Suite\nData Science & Engineering)"] -->|"Passes Baseline"| Strategy{"2. Choose Online Strategy\nBased on UX Risk & Volume"}
    Strategy -->|"High Volume B2C / Business KPIs"| AB["A/B Traffic Split\n(Control vs Treatment)"]
    Strategy -->|"High-Risk UX Consistency"| Shad["Shadow Deployment\n(Invisible Log-Only SxS\nOR Visible UAT UI)"]

    AB & Shad --> Check{"Online Quality Matches\nOffline Predictions?"}
    Check -->|"Yes"| Promote["Promote Candidate Model\nwith SRE Monitoring"]
    Check -->|"No (Diagnostic Gap)"| Gap1["1. Diff Prod Logs vs Offline Suite"]
    Gap1 --> Gap2["2. Anonymize & Add Missed Cases to Offline Set"]
    Gap2 --> Gap3["3. Re-Run Offline -> Verify Reproduction"]
    Gap3 --> Gap4["4. Hill-Climb / Optimize Prompts & Tools"]
    Gap4 --> Off
```

---

## 4. Alignment With `agents-cli` Workflows (`google-agents-cli-eval` & `observability`)

When closing diagnostic gaps in an ADK + `agents-cli` repository:
- **Sanitize before committing:** Strip personal data, API tokens, and credentials from every production turn and tool output before saving failing sessions into your offline `EvaluationDataset`.
- **Fail-first reproduction rule:** Confirm any newly added production case actually *fails* on the current agent/model via `agents-cli eval run` before editing prompts—a check no configured metric catches will pass blindly.
- **Keep train vs. holdout splits clean:** Tune instructions on your training split and verify against held-out cases plus post-redeploy live traffic grouped by `service_version`.

---

## 5. Applying These Principles From Scratch in Any New Project

To build a safe, self-correcting offline-to-online model upgrade pipeline in any new AI system:

1. **Always Gate Online Experiments Behind Offline Baselines:** Never send candidate models to production users until offline computable and judge checks match or beat the current production baseline.
2. **Default High-Risk Workflows to Invisible Shadow Mode First:** Log side-by-side outputs silently with zero user exposure when consistency, code correctness, or compliance risk is high; use A/B splits when measuring downstream conversion or CTR.
3. **Involve Engineering, Data Science & SRE Early:** Plan traffic routing, shadow capacity/latency doubling, and explicit/implicit user feedback metrics jointly before kicking off online rollouts.
4. **Convert Every Online Discrepancy Into a Permanent Offline Case:** Treat "passed offline / failed online" mismatches as dataset blind spots—anonymize failing logs, reproduce them offline first, hill-climb prompts, and only re-test online once all offline checks pass.
5. **Re-Run Full SxS / Evaluation After Each Fix:** Keep online failures looping straight back into offline regression suites so future model upgrades start from an ever more realistic benchmark.
