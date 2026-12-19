# Gen AI-Specific Technical Debt

## Purpose of This Document

When upgrading a generative AI or agentic system to a newer model, the hardest failures often come not from the new model itself, but from **accumulated generative technical debt**: cluttered legacy prompts tuned for older model quirks, informal "vibe evaluations," and stale golden datasets whose underlying facts changed. This guide explains **the four prompt-engineering anti-patterns to refactor during an upgrade**, clarifies the difference between **factuality drift** and **data drift**, maps the **seven reusable GenAIOps (`LLMOps`) building blocks** that turn upgrades from brittle manual projects into repeatable operations, and lists the external dependency shifts your architecture should monitor continuously.

## What This Document Covers

1. **Unwinding Prompt Engineering Technical Debt:** Refactoring *Spaghetti Prompting*, *Hocus Pocus Prompting*, *Prompt Overload*, and *Unintentional Hill Climbing*—plus why "vibe checks" break upgrades.
2. **Factuality Drift vs. Data Drift:** Keeping golden evaluation answers synchronized with evolving policies and shifting user traffic.
3. **Scaling Repeatable Upgrades With GenAIOps (`LLMOps`):** Seven operational building blocks connecting telemetry, traffic routing, versioned datasets, harnesses, and prompt registries.
4. **Architecting for Long-Term Dependency & External Change Resilience:** Monitoring embeddings, tools, knowledge bases, scale surges, and intent shifts.
5. **Applying These Principles From Scratch in Any New Project:** Practical blueprint (aligned with `agents-cli` workflows) for keeping prompts clean and upgrades repeatable.

---

## 1. Unwinding Prompt Engineering Technical Debt

Early in an AI project, editing a system prompt is the fastest way to steer behavior. Across months of fixes, however, incremental prompt patches accumulate technical debt. Because **older models required heavy scaffolding and quirks that confuse stronger modern reasoning models**, carrying over bloated legacy prompts into a new Gemini version frequently *degrades* accuracy.

Refactor these **four prompt anti-patterns** deliberately as part of every major upgrade—and replace subjective *"vibe evaluations"* with quantified benchmark runs:

| Anti-Pattern | What It Looks Like | Why It Breaks Model Upgrades |
| :--- | :--- | :--- |
| **Spaghetti prompting** | Tangled instructions and ad-hoc constraints layered haphazardly over time into unstructured walls of text. | Creates hidden rule conflicts and erratic responses when stronger models interpret literal wording strictly. |
| **Hocus pocus prompting** | Embedding superstitious "magic words" tuned around a legacy model's quirks. | Newer models lack those quirks, turning magic phrases into noise or unintended steering signals. |
| **Prompt overload** | Stuffing system instructions with dozens of narrow edge cases and inline examples. | Bloats token cost and dilutes attention away from core business rules *(also a key `agents-cli` cost lever to prune before climbing)*. |
| **Unintentional hill climbing** | Tuning prompt templates against a small, unrepresentative handful of queries. | Achieves false confidence locally while failing to generalize across diverse live production inputs. |

---

## 2. Factuality Drift vs. Data Drift

Legacy evaluation suites fail silently when teams confuse two distinct forms of drift:

- **Factuality drift:** Outputs that used to be correct become wrong later because **underlying real-world facts changed** (for instance, an updated HR return/leave policy). If your agent correctly answers using the new knowledge base while the golden test set still expects the old answer, the upgrade looks falsely regressed until evaluation references are refreshed.
- **Data drift:** Shifts in the statistical distribution of incoming **user queries, intents, and topics** over time.

Tracking dataset lineage alongside live traffic logs separates true model degradation from outdated ground truth.

---

## 3. Seven Reusable GenAIOps (`LLMOps`) Building Blocks

Because model deprecations recur continuously, treating each upgrade as a manual one-off effort cannot scale. Investing in **GenAIOps (`LLMOps`)** turns future migrations into fast, repeatable engineering cycles:

```mermaid
flowchart TB
    Reg["7. Prompt & Config Registry\n(Externalized Templates & Params)"] --> Route["2. Model Routing & Traffic Split\n(A/B, Shadow Mode & Fast Rollback)"]
    DataVer["4. Dataset Versioning & Lineage\n(Sync w/ Policy & Fact Changes)"] --> Pipe["3. Automated Eval Pipeline\n(CI-Triggered Checks)"]
    Harness["6. Agent Testing Harness\n(Sandbox Multi-Turn & Tool Sims)"] --> Pipe
    Pipe --> Track["5. Experiment Tracker\n(Logs Dataset, Prompt, Model & Scores)"]
    Route --> Tele["1. Production Telemetry & Logs\n(Traces, Behavior & User Feedback)"]
    Tele -->|"Expose Data/Fact Drift"| DataVer
```

| GenAIOps Building Block | Operational Role During Upgrades |
| :--- | :--- |
| **1. Production telemetry & logs** | Captures full agent traces, user interaction paths, and explicit feedback (`thumbs up/down`) needed to build realistic upgrade tests. |
| **2. Model routing & traffic-splitting middleware** | Routes live traffic cleanly across model versions for shadow comparisons, gradual A/B splits, and instant rollback without redeploying callers. |
| **3. Automated evaluation pipelines** | Executes offline evaluations automatically via CI on every prompt edit or candidate model swap (`agents-cli eval run`). |
| **4. Evaluation dataset versioning & lineage** | Ties datasets cleanly to current knowledge sources and origin traces so factuality drift never triggers false alarms. |
| **5. Evaluation experiment tracking** | Records dataset version, prompt revision, agent version, model ID, code commit, and scores together to make hill climbing auditable. |
| **6. Agent testing harnesses** | Exercises multi-turn conversations, tool calls, and decision planning inside safe offline sandboxes. |
| **7. Prompt & configuration registries** | Decouples prompt templates and sampling settings (`temperature`, `thinking`) from application code for rapid iteration and rollback. |

---

## 4. Monitoring External Dependencies for Long-Term Resilience

Beyond swapping the foundation model itself, resilient production AI architectures continuously monitor six external shifts that interact with upgrades:
- **Embedding version upgrades** (retrieval relevance shifts when embedding spaces change)
- **Tool upgrades** (API signature, latency, or payload changes inside agent tools)
- **Changes in factuality** (world knowledge or internal policy updates)
- **Knowledge base & data source updates** (new/edited RAG documents and indexes)
- **Traffic volume surges** (step-function growth in concurrent users stressing rate limits and latency)
- **Shifting user activity distributions** (newly emerging customer intents and topics)

---

## 5. Applying These Principles From Scratch in Any New Project

To keep generative technical debt low and future model upgrades painless in any new project:

1. **Prune & Structure Prompts Before Every Upgrade:** Remove legacy model "magic words," merge duplicate or conflicting rules (`Spaghetti` / `Prompt Overload`), and keep core instructions concise and modular.
2. **Externalize Prompts & Model Configs From Code:** Store system instructions, model names, and sampling parameters in versioned config/registries rather than hardcoding literals across handlers.
3. **Track Dataset Lineage Against Knowledge Sources:** Tie every golden expected answer to its source policy version and date so factuality drift updates trigger dataset refreshes cleanly.
4. **Automate Replay & Experiment Tracking (`agents-cli eval`):** Log `prompt + dataset + model + agent revision + scores` on every run—testing across both `train` and held-out sets to stop unintentional hill climbing early.
5. **Pair Telemetry With Dynamic Routing Middleware:** Combine full OpenTelemetry tracing, user feedback capture, and traffic routing so shadow evaluations and instant rollbacks require zero code rewrites.
