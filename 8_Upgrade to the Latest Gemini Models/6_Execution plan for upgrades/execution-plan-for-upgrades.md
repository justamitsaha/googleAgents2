# Execution Plan for Model Upgrades

## Purpose of This Document

Knowing *why* model upgrades are risky or *what* technical debt can block them only helps once your team has a concrete, step-by-step operational playbook. This guide shows how to split upgrade work cleanly into parallel **Deterministic SDLC tasks** and **ML / Statistical Quality tasks**, then walks through a repeatable **five-phase execution framework**—from scoping and baselining through simplification, staged load/shadow/A/B validation, `100%` rollover, and continuous post-launch sustainment.

## What This Document Covers

1. **Two Parallel Workstreams (`Deterministic SDLC` vs. `Output Quality ML`):** Separating API/parameter engineering fixes from statistical quality benchmarks.
2. **The Five-Phase Upgrade Execution Framework:** Detailed actions across Scoping, Baselining & Code Updates, Analysis & Simplification, Online Staging & Load Testing, and Production Rollout.
3. **Why Optimization Should Actively Simplify:** Using stronger models to shorten prompts, condense chains, and retire legacy fine-tunes.
4. **Alignment With `agents-cli` Release Gates (`eval`, `observability`, `deploy`):** Carrying clean pre-deploy evidence into reversible traffic shifts.
5. **Applying These Principles From Scratch in Any New Project:** Turnkey blueprint for repeatable, automated model migrations.

---

## 1. Split Upgrade Tasks Into Two Parallel Tracks

Upgrading a foundation model succeeds when teams run two distinct engineering workstreams side by side rather than mixing them into ad-hoc manual trials:

| Track | Scope of Work | Examples | How You Verify |
| :--- | :--- | :--- | :--- |
| **Deterministic SDLC Tasks** | Code, SDK, parameter, and API plumbing updates | Adjusting thinking-level parameters, adapting changed response schemas, forwarding thought tokens/signatures across multi-turn or tool calls. | Standard software unit/integration tests and CI/CD pipelines. |
| **Output Quality *(ML / Stats)* Tasks** | Shifts in model reasoning, style, length, accuracy, or safety | Tone drift, instruction compliance, tool-choice quality, formatting stability across diverse edge cases. | Quantitative offline evaluations on golden sets plus live shadow / A/B metrics. |

---

## 2. The Five-Phase Model Upgrade Framework

Move sequentially through five structured gates so every migration stays measurable and reversible:

```mermaid
flowchart TB
    P1["Phase 1: Scoping & Preparation\nReview Migration Guide & Model Cards\n+ Scope Effort + Build GenAIOps Foundation"] --> P2["Phase 2: Baseline Evals & Code Updates\nDefine Acceptance Criteria + Curate Golden Sets\n+ Update Code/Params & CI + Compare Old vs New Offline"]
    P2 --> P3["Phase 3: Analysis & Optimization\nHill-Climb Failures + Simplify\n(Shorten Prompts / Collapse Chains / Retire Fine-Tunes)"]
    P3 --> P4["Phase 4: Online Testing & Staging\nWrite Traffic-Split, Logging & Rollback Plan\n+ Run Load Tests vs Latency/Throughput SLOs"]
    P4 --> P5["Phase 5: Rollout & Production\nShadow / A/B -> Verify Live Acceptance Criteria\n-> 100% Production Rollover + Continuous Drift Monitoring"]
```

### Phase 1: Scoping and Preparation
- **Review documentation:** Read the migration guide and target **model cards** to confirm capability parity (regions, caching, thinking controls, modalities).
- **Scope the migration effort:** Estimate engineering, evaluation, and infrastructure capacity and timeline upfront.
- **Build a reusable GenAIOps foundation:** Design registries, routing, and eval pipelines for ongoing future upgrades rather than a one-time script.

### Phase 2: Baseline Evaluations and Code Updates
- **Establish acceptance criteria:** Lock quantitative pass bars before tuning—covering offline output quality, online business metrics, latency SLOs, and per-request cost budgets.
- **Prepare offline evaluation data:** Document evaluation requirements, write an evaluation plan, and curate/refresh golden evaluation datasets.
- **Perform code updates & regression tests:** Update SDK parameters and response handling for the target model and verify zero breakage through standard CI regression suites.
- **Run comparative offline evaluations:** Measure the incumbent model directly against the candidate model across your golden suites.

### Phase 3: Analysis and Optimization
- **Analyze and hill climb:** Inspect failure clusters and rationales where the candidate trails the baseline, refining instructions systematically.
- **Aim to simplify:** Because newer models possess stronger native reasoning, look actively for opportunities to **shorten bloated prompts, retire specialized fine-tuned models, and collapse multi-step prompt chains**.

### Phase 4: Online Testing and Staging
- **Develop a deployment plan:** Specify traffic-splitting rules, telemetry/log schemas, and explicit **rollback triggers** before exposing real users.
- **Conduct load testing:** Stress-test staging infrastructure against peak traffic to verify latency and throughput SLOs under the new model's token profile.

### Phase 5: Rollout and Production
- **Deploy via shadow mode or A/B test:** Validate live production traffic safely without risking 100% of user experiences immediately.
- **Verify online acceptance criteria:** Confirm live user KPIs, quality monitors, latency, and cost match pre-defined thresholds.
- **Execute full production rollover:** Shift **100%** of live traffic onto the new model cleanly.
- **Sustain and monitor:** Keep online quality monitors and telemetry active continuously to detect emerging data drift, factuality drift, or regressions.

---

## 3. Practical Alignment With `agents-cli` Workflows (`eval`, `observability`, `deploy`)

- **Phase 2 & 3 (`google-agents-cli-eval`):** Record baseline `summary_metrics[].mean_score`, per-case scores, token counts, and latencies across identical train and holdout sets using `agents-cli eval run`, requiring every case to pass agreed thresholds after final prompt simplifications.
- **Phase 4 & 5 (`google-agents-cli-observability` & `deploy`):** Confirm `service.version` attribution, `gen_ai.*` trace attributes, and Cloud Monitoring quality alerts are active before rolling over traffic, enabling clean post-switch verification and instant rollback if live scores dip.

---

## 4. Applying These Principles From Scratch in Any New Project

To turn future Gemini model upgrades into low-risk routine operations in any new project:

1. **Maintain Parallel Engineering & Eval Checklists:** Track API/parameter updates (such as thinking configs or thought signatures) in CI separately from generative output quality benchmarks.
2. **Write Down Explicit Acceptance Criteria Before Swapping Models:** Define quality, safety, latency, and cost pass thresholds upfront before evaluating candidate models.
3. **Treat Prompt Simplification as a First-Class Optimization Goal:** Test trimming legacy workarounds, prompt chains, and custom fine-tunes whenever stepping up to a stronger model generation.
4. **Always Load-Test and Write Rollback Plans Before Live Exposure:** Verify staging throughput and automatic rollback triggers *before* enabling A/B or shadow routing.
5. **Transition Gradually (`Offline -> Shadow/A/B -> 100% -> Continuous Monitor`):** Never jump straight from local dev to 100% live traffic, and keep drift monitoring running permanently after rollover.
