# Exploring the Hill Climbing Toolbox

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Applying the hill climbing toolbox and trajectories`)
> **Lesson:** 5 — Exploring the hill climbing toolbox

## Purpose of This Document

When an agent fails an evaluation, developers frequently reach straight for whatever lever feels easiest—usually rewriting a prompt or swapping to a larger model. Without knowing *which* architectural layer actually caused the failure, random edits trade visible errors for invisible regressions. This guide introduces the **six-layer hill climbing toolbox** and explains why **diagnosis before adjustment** is the core rule that connects trajectory failures to reliable improvements.

---

## What This Document Covers

1. **The Six Hill Climbing Layers:** Every surface you can tune—from the underlying model and prompts up to tools, context/RAG, multi-agent design, and surrounding UX/dependencies.
2. **Why Layers Are Non-Hierarchical:** Selecting a layer based on diagnosed failure mechanisms rather than engineering habit or personal preference.
3. **Diagnosis as the Central Activity:** Why blind tweaks break interacting components, how symptom patching masks cross-layer root causes, and how diagnosis supplies the causal `"because"` in a scientific hypothesis.
4. **Mapping the Toolbox to `agents-cli` & ADK 2.0:** Connecting each of the six layers to concrete evaluation diagnostics and levers in `agents-cli`.
5. **Applying These Principles From Scratch in Any New Project:** How to structure a new agent project so every layer can be diagnosed cleanly and modified independently.

---

## 1. The Six Hill Climbing Layers

Any deliberate change to a generative or agentic system happens inside one specific architectural layer. Organizing those levers into **six distinct layers** prevents teams from tunnel-visioning on prompts alone when the true bottleneck lives in retrieval, tool schemas, agent topology, or external UX.

```mermaid
flowchart LR
    Diag["Trajectory & Metric Diagnosis\n(Locate WHERE & WHY it failed)"] --> Choice{"Which Layer Holds\nthe Root Cause?"}
    Choice -->|"Reasoning limits / cost / speed"| L1["1. Model Layer\nModels & generation params"]
    Choice -->|"Ambiguous rules / formatting"| L2["2. Prompt Layer\nInstructions, few-shots, opt"]
    Choice -->|"Wrong tool call / schema bloat"| L3["3. Tool & Skill Layer\nDesigns, descriptions, pruning"]
    Choice -->|"Missing facts / context overflow"| L4["4. Framework & Context Layer\nContext mgmt, RAG, framework cfg"]
    Choice -->|"Overloaded single agent / handoffs"| L5["5. Agent Design Layer\nTask split/fusion, multi-agent"]
    Choice -->|"Upstream APIs / output UX"| L6["6. System & UX Layer\nDependencies & user interaction"]
```

| Layer | Typical Interventions | When Diagnosis Points Here |
| :--- | :--- | :--- |
| **1. Model layer** | Swapping models, tuning models, adjusting generation and sampling parameters (such as thinking budget or decoding settings). | Base reasoning capability is insufficient, outputs violate latency/cost budgets, or thinking depth is miscalibrated for task difficulty. |
| **2. Prompt layer** | Refining system instructions, adding targeted few-shot examples, or using automated prompt optimization. | The model has the right facts and tools, yet misinterprets domain policy, edge-case rules, tone, or output structure. |
| **3. Tool and skill layer** | Improving tool designs and docstrings, aggregating frequently paired actions into cohesive skills, and pruning redundant or unused tools/skills. | The agent picks the wrong tool, passes malformed arguments, wastes turns stitching fragmented APIs together, or suffers context bloat from too many schemas. |
| **4. Framework and context layer** | Managing conversation/execution context, improving Retrieval-Augmented Generation (RAG), and tuning framework runtime configuration. | The agent lacks required grounding facts, chokes on noisy or oversized retrieved chunks, or hits state/compaction/framework execution bottlenecks. |
| **5. Agent design layer** | Decomposing overly broad tasks, fusing redundant agent hops, and restructuring multi-agent orchestration topologies. | One agent juggles too many conflicting responsibilities, or excessive handoffs between sub-agents introduce latency, drift, or broken state. |
| **6. System and user experience (UX) layer** | Modifying dependencies outside the agent (backend APIs, latency/data contracts) and redesigning how users provide inputs or consume outputs. | Upstream data services return incomplete/stale payloads, or asking the user to clarify/confirm in the UI eliminates impossible guesswork inside the agent. |

### Layers Are Not Ranked
A crucial insight of the toolbox is that **none of the six layers sits "above" or "below" the others in legitimacy**. Swapping a model (Layer 1) and redesigning how an application collects user confirmation in the UI (Layer 6) are equally valid engineering fixes. What determines which layer you edit on a given round is **diagnosis**, never habit or convenience.

*(In the broader course roadmap, these layers map directly to upcoming modules: Model & Prompt in Module 3, Tools & Skills in Module 4, Framework & Context in Module 5, and Agent Design & Surrounding System in Module 6.)*

---

## 2. Diagnosis as the Central Activity

The single most important rule of hill climbing is simple: **diagnose before you adjust anything.**

Every lever in the toolbox feels tempting when staring at a low evaluation score. Yet editing any layer without first isolating the root cause turns engineering into guessing—and in generative systems, guessing causes regressions that are notoriously hard to unwind.

### Why Blind Tweaks Fail Quietly
Generative and agentic systems consist of **tightly interacting parts**:
- **Cross-case regressions:** A quick prompt edit that rescues one failing test case can silently alter behavior on unrelated user queries.
- **Cross-metric trade-offs:** Swapping to a larger or heavier-reasoning model to raise accuracy can blow right past your latency or token-cost budget.
- **Masking root causes:** When a problem originates in Layer 4 (stale RAG chunks) or Layer 3 (ambiguous tool parameters) and you try to "patch around it" in Layer 2 (system instructions), you trade a visible failure for a hidden one. The underlying root cause stays untouched and resurfaces later in a different shape.

### Diagnosis Supplies the `"because"`
Recall the scientific hypothesis template from the 8-step loop:

```text
If I change X in the system,
then metric A improves while metrics B and C hold,
because <mechanism>.
```

Diagnosis is the work of uncovering **"why"**—pinpointing *where* along the execution trajectory the system broke down and *what mechanism* produced the error. **Diagnosis supplies the `"because"`**:
- **With diagnosis:** `"If I merge tools A and B in Layer 3, then latency drops while quality holds, because trajectories show the agent calls A then B sequentially on 80% of requests."`
- **Without diagnosis:** `"If I reword the prompt, maybe the score goes up"`—a wish, not an experiment.

---

## 3. Bridging the Toolbox to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` evaluation loop (`google-agents-cli-eval/references/hillclimb.md`) enforces diagnosis-first selection across all six layers:

- **Locating the layer from traces (`train` only):** Inspect judge `explanation` fields together with the step-by-step turns and tool calls inside `evaluation_dataset[0].eval_cases[].agent_data` in `artifacts/grade_results/results_<timestamp>.json`. Reading trajectories prevents misattributing a **Tool layer** parameter mismatch or a **Context layer** missing retrieval chunk as a **Prompt layer** wording bug.
- **Targeting concrete levers by root cause:**
  - *Model layer:* Switching model tier or adjusting thinking budget (with user agreement before model changes).
  - *Prompt layer:* Fixing a specific missing rule or stripping contradictory/dead instructions (including rules left over from older models), and keeping automated optimization (`agents-cli eval optimize`) strictly opt-in.
  - *Tool and skill layer:* Improving tool descriptions, trimming oversized tool payloads to only fields the agent uses, pruning unused tools (since every tool schema rides along on every model call), and merging tools that are always called together.
  - *Framework and context layer:* Reusing stable instruction/document prefixes for caching and controlling multi-turn context growth.
- **Zero-leakage rule:** Whatever layer you edit, express the fix in general behavioral terms—never paste specific eval inputs, transcripts, judge rationales, or reference answers into instructions or readable context.

---

## 4. Applying These Principles From Scratch in Any New Project

Design a new agent codebase so all six layers are cleanly separated, observable, and independently testable:

1. **Tag Failures to Layers Before Writing Fixes:**
   - During spec and test triage, require every logged failure in your `train` set to carry a **Layer Tag (`Model`, `Prompt`, `Tool/Skill`, `Framework/Context`, `Agent Design`, or `System/UX`)** plus a one-sentence trajectory `"because"` before anyone edits code or prompts.
2. **Enforce Clean Boundaries Between Layers (Spec-Driven Development / SDD):**
   - Document expected behaviors via Gherkin `Given / When / Then` scenarios decoupled from implementation layer choices—specs define *what* must succeed, while trajectory diagnosis picks *which layer* solves the gap.
   - Keep system instructions (Layer 2), tool schemas/implementations (Layer 3), retrieval/context logic (Layer 4), and workflow orchestration topologies (Layer 5, e.g., ADK `Workflow` stages) in separate modules so single-layer hypotheses stay one clean, reversible diff.
3. **Avoid Prompt Patching for Systemic Bugs:**
   - Treat "add another `NEVER do X` bullet to the prompt" as a code smell whenever trajectory logs show missing upstream data (Layer 6), ambiguous tool outputs (Layer 3), or missing RAG chunks (Layer 4). Fix the layer where the defect actually lives.
4. **Verify Deterministically Offline Before Live Evals:**
   - Cover Layer 3 (tool contracts, payload trimming, schema validation), Layer 4 (context assembly/retrieval unit checks), and Layer 5 (workflow state transitions) with fast offline unit tests before running full LLM evaluations across `train` and `holdout` splits.
