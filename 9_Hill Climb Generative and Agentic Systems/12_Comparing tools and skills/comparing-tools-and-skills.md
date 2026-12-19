# Comparing Tools and Skills

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Discovering hill climbing tools and skills`)
> **Lesson:** 12 — Comparing tools and skills

## Purpose of This Document

Both **tools** and **skills** expand what an agent can accomplish, yet diagnosing and hill climbing a failing skill feels dramatically harder than debugging a broken tool. Because skills inject domain instructions directly into the main agent's shared context rather than exposing an explicit JSON call boundary or isolated subagent state, failures blur into internal reasoning. This guide explains *why* tools and skills behave differently across **Selection**, **Calling**, and **Understanding**, and introduces a structured **three-step framework** to isolate, refine, or decompose underperforming skills.

---

## What This Document Covers

1. **Tools vs. Skills:** Functional scope, context isolation (shared main-agent context vs. dedicated subagent context), and cross-skill interference.
2. **Observability Gap Across Three Stages:** Comparing `Selection`, `Calling`, and `Understanding` for discrete tools versus blended skills.
3. **Three-Step Framework for Hill Climbing Skills:** **Isolating the failure point** (`Wrong skill`, `Reasoning drift`, `Tool error`), **targeted single-point hill climbing**, and **decomposing into sub-skills or a subagent**.
4. **Bridging to `agents-cli` (`google-agents-cli-eval` & ADK 2.0):** Using trajectory inspection and agent/workflow boundaries when skills outgrow a single shared context.
5. **Applying These Principles From Scratch in Any New Project:** Practical rules for choosing tool vs. skill vs. subagent boundaries early, and pairing them with offline verification.

---

## 1. Differentiating Tools and Skills

At a high level, tools and skills solve different levels of abstraction:
- **Tool:** A **discrete, callable function** performing one bounded action (for example, searching the web or calling a specific REST endpoint).
- **Skill:** A **goal-driven behavior** packaging domain instructions and workflows to execute a broader multi-step task, typically orchestrating one or more tools along the way.

Skills can replace lightweight subagents in simpler systems because you do not have to wire up separate agent handoffs. That convenience comes with an architectural trade-off:

```mermaid
flowchart LR
    subgraph Shared["Main Agent Context (No Isolation)"]
        MI["Main System Instructions"]
        S1["Skill A Instructions"]
        S2["Skill B Instructions"]
        T["Shared Tool Schemas"]
        MI --- S1 --- S2 --- T
    end
    Shared -->|"Overloaded / Cross-Interference"| Iso["Promote to Subagent\n(Own Context, Instructions & Tools)"]
```

Unlike a **subagent**—which runs inside its own context window with dedicated system instructions and a scoped tool subset—**a skill executes inside the main agent's context**. Multiple loaded skills share the exact same conversation history and attention budget, so instructions from one skill can silently influence or conflict with another.

---

## 2. Why Skills Are Harder to Hill Climb Than Tools

When comparing tools and skills across the three tool-use stages introduced in the previous lesson, **every stage that has a sharp boundary for a tool becomes implicit and blended for a skill**:

| Stage | Tools (Explicit & Discrete) | Skills (Implicit & Blended) |
| :--- | :--- | :--- |
| **Selection** | **Obvious:** Model ends generation with an explicit structured tool call—easy to score selection accuracy directly. | **Subtle:** Happens silently inside the model's internal thinking; often detectable only indirectly when the model eventually calls one of the skill's underlying tools. |
| **Calling** | **Obvious:** Driven by an explicit invocation that can be deterministically schema-checked and scored pass/fail. | **Not discrete:** Skills have no explicit function-call boundary, making it difficult to pinpoint the exact turn where skill instructions began driving behavior. |
| **Understanding** | **Easy to locate:** Isolated cleanly to the generation step immediately following a tool response. | **Hidden:** Understanding of skill guidance lives inside internal reasoning tokens and blends into broader planning, masking root causes. |

Because multiple skills can co-activate within a single response, trace analysis alone cannot always point to a single JSON validation error the way it can for a malformed tool call.

---

## 3. The Three-Step Framework for Hill Climbing Skills

To diagnose and improve an underperforming skill without turning edits into guesswork, apply this structured escalation loop:

```mermaid
flowchart TD
    Fail["Skill-Related Failure in Trajectory"] --> Step1["Step 1: Isolate the Failure Point"]
    Step1 --> W["Wrong Skill Fired"]
    Step1 --> D["Reasoning Drift\n(Ignored Skill Instructions)"]
    Step1 --> E["Tool Error Inside Skill"]
    W --> FixW["Step 2: Tune When-to-Use\nTrigger Instructions"]
    D --> FixD["Step 2: Refine Domain\nInstructions Inside Skill"]
    E --> FixE["Step 2: Apply D.U.M.B.\nFixes to Skill's Tools"]
    FixW --> Check{"Fixed After Isolated\nEval Round?"}
    FixD --> Check
    FixE --> Check
    Check -- "Yes" --> Done["Keep Validated Change"]
    Check -- "No (Still Fails or Interferes)" --> Step3["Step 3: Decompose the Skill\nSplit into Focused Sub-Skills or Dedicated Subagent"]
```

### Step 1: Isolate the Failure Point
First, read the trajectory carefully to separate *which* failure mode occurred:
- **Wrong skill:** The model selected and followed the instructions of the wrong skill for the user's intent.
- **Reasoning drift:** The right skill was active, but the model's reasoning deviated from the skill's step-by-step instructions.
- **Tool error:** The reasoning matched the skill, but an underlying tool inside the skill failed selection, schema calling, or response comprehension.

### Step 2: Hill Climb the Error (One Point at a Time)
Apply **one targeted change** matched strictly to Step 1's diagnosis so outcomes stay attributable:
- *Wrong skill fired:* Tighten the trigger criteria telling the main agent **when** to activate (and *not* activate) that skill.
- *Reasoning drift:* Clarify the ambiguous workflow steps or edge-case instructions inside the skill itself.
- *Tool error:* Audit and refactor the skill's underlying tools using the **D.U.M.B.** principles (`Descriptive`, `Uniform`, `Minimal`, `Basic`).

### Step 3: Decompose the Skill
If single-point refinements still stall or if neighboring skills keep interfering inside the shared context:
- Split an overly broad skill into smaller, tightly focused **sub-skills**, or
- **Convert the skill into a dedicated subagent** (or ADK workflow stage) carrying its own isolated context window, focused system instructions, and minimal tool subset.

That explicit isolation restores clean observability, smaller tool lists, and straightforward root cause analysis.

---

## 4. Bridging to `agents-cli` (`google-agents-cli-eval` & ADK 2.0)

In `agents-cli` workflows (`google-agents-cli-eval/references/hillclimb.md`), diagnosing shared-context skill bottlenecks connects directly to both accuracy and cost optimization:
- **Inspecting `agent_data` for drift vs. tool errors:** Examining `eval_cases[].agent_data` trajectories on `train` splits lets you verify whether an agent selected the wrong tool inside a skill or drifted away from instructions before calling any tool.
- **Reducing context clutter:** Keeping each agent or ADK `Workflow` step scoped strictly to the tools and instructions its subtask requires avoids both cross-skill interference and the token overhead of carrying unused schemas and rules in every model turn.
- **Holdout protection across decompositions:** Whenever you split a skill into sub-skills or extract a subagent, treat that architectural refactor as one hypothesis tested against your existing `train` and held-back `holdout` baseline above run-to-run noise.

---

## 5. Applying These Principles From Scratch in Any New Project

Use these boundaries whenever adding new capabilities to an agent project:

1. **Choose the Right Abstraction Level Upfront (Tool vs. Skill vs. Subagent):**
   - Expose atomic APIs/queries as **D.U.M.B. tools**.
   - Package cohesive multi-step domain guidance as a **skill** only while instructions stay concise and do not conflict with sibling skills in the main context.
   - Graduate a domain workflow to an **isolated subagent / workflow node** as soon as it requires specialized tools, heavy rules, or independent evaluation.
2. **Define Explicit Trigger Boundaries in Specs (SDD & Gherkin):**
   - Write `Given / When / Then` acceptance scenarios specifying *both* when a skill should apply and **negative trigger cases** where a sibling skill owns the request, preventing silent cross-activation.
3. **Keep Skill Tools Testable Deterministically Offline:**
   - Every tool orchestrated by a skill should remain unit-testable offline (schema validation, defaults, uniform responses) with `unittest`/`pytest` so `Tool error` causes are ruled out deterministically before tuning prompt/skill wording.
4. **Promote to Isolation Instead of Endless Prompt Stacking:**
   - If two consecutive isolated skill-instruction rounds fail to lift `train` and `holdout` above noise due to shared-context drift, stop stacking rules into the main context and decompose into a dedicated subagent boundary.
