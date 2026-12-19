# Planning and Strategy for Model Upgrades

## Purpose of This Document

Foundation model upgrades are unavoidable in production—both to stay competitive with stronger capabilities and because older model versions are eventually deprecated. Treating a model swap as a simple drop-in string change risks silent format breakage, degraded answers on previously solved prompts, and blown latency or cost SLOs. This guide explains **why production model upgrades balance clear baseline advantages against silent regression risk**, defines the **three distinct types of regression tests** (`code`, `load`, and `output quality`), and covers the **three operational prerequisites** (`stack compatibility`, `feature availability`, and `cost boundaries`) you should verify *before* running full quality evaluations.

## What This Document Covers

1. **Why Production Model Upgrades Are Necessary Yet Risky:** Balancing deprecation timelines and competitive capabilities against silent behavior regressions.
2. **Checking Prerequisites Before Quality Evaluations:** Confirming regional stack compatibility, required platform features, and token-pricing budgets upfront.
3. **Three Required Regression Test Pillars:** Differentiating software **Code Regression Tests**, infrastructure **Load Tests**, and ML/DS **Model Output Quality Evaluations**.
4. **Upgrade Validation Flow & `agents-cli` Alignment:** Walking from prerequisite checks through staged regression gates before switching live traffic.
5. **Applying These Principles From Scratch in Any New Project:** Practical blueprint to treat every model migration as a measurable, risk-managed engineering release.

---

## 1. Why Model Upgrades Are Hard—Yet Mandatory

Model providers continuously release stronger models and periodically **retire older model versions**, making upgrades an ongoing operational necessity rather than an optional experiment.

Upgrading an existing production system gives you one major advantage alongside one major hazard:
- **The Advantage *(Known Production Baselines)*:** A live application already has concrete telemetry defining "what good enough looks like"—measured baselines for output quality, latency percentiles, and per-request cost.
- **The Risk *(Silent Behavioral Regressions)*:** Unlike deterministic libraries, changing a foundation model can quietly alter response tone, break downstream JSON/tool formatting, or fail on edge-case inputs that the older model handled cleanly.

Because of this risk, model upgrades must never be treated as untested drop-in replacements—you need a formal regression strategy before routing production users to the candidate model.

---

## 2. Check Operational Prerequisites First

Before spending time or judge compute running full quality evaluations, verify three disqualifying operational constraints upfront:

| Prerequisite Check | Question Answered | Why Check Early |
| :--- | :--- | :--- |
| **1. Stack Compatibility** | Is the target model version available in all required Google Cloud regions? | Regional unavailability blocks compliant or low-latency deployment regardless of benchmark scores. |
| **2. Feature Availability** | Does the new model support every platform capability your app relies on (e.g., fine-tuning, context caching)? | Dropping context caching or fine-tuning support breaks architecture assumptions and invalidates cost forecasts. |
| **3. Cost Boundaries** | How does the new model's token pricing scale against typical production traffic volumes? | Estimating token spend against real traffic volume catches budget overruns *before* running expensive test suites. |

---

## 3. Three Distinct Types of Regression Tests

A reliable upgrade plan pairs three complementary validation lenses—each catching failures the others cannot see:

| Test Pillar | Engineering Lens | What It Verifies | Why It Matters on Model Upgrades |
| :--- | :--- | :--- | :--- |
| **1. Code Regression Tests** | Software Engineering *(Unit tests, CI/CD)* | Client integration code, SDK request/response parsing, schemas, and deterministic guardrails. | Confirms updated SDK parameters or response fields do not break application plumbing. |
| **2. Load Tests** | Infrastructure *(Throughput, Latency, SLOs)* | Behavior under realistic and peak production traffic volumes. | Latency, throughput, and token generation volume often shift markedly across model generations, directly affecting SLOs. |
| **3. Model Output Quality Tests** | ML / Data Science *(Generative & Agentic Evaluations)* | Answer quality, format adherence, tool choices, and style consistency against baseline outputs. | Detects subtle accuracy drops, instruction drift, or edge-case failures on inputs the prior version solved—the hardest regression class to test. |

```mermaid
flowchart TB
    Start["Candidate Gemini Model\n(New Capabilities / Deprecation Replacement)"] --> Pre{"1. Check Prerequisites\nRegions + Features + Cost Budget"}
    Pre -->|"Blocked"| Stop["Defer or Adjust Architecture\nBefore Evaluating"]
    Pre -->|"Clear"| T1["2. Code Regression Tests\n(CI/CD & Integration Checks)"]
    T1 --> T2["3. Infrastructure Load Tests\n(Latency, Throughput & Token SLOs)"]
    T2 --> T3["4. Output Quality Evaluations\n(Compare vs Production Baseline\nvia Reference + LLM Judges)"]
    T3 --> Gate{"All 3 Pillars Pass\nWithout Regression?"}
    Gate -->|"No"| Tune["Tune Prompts / Configs / Thresholds"] --> T1
    Gate -->|"Yes"| Roll["Staged Rollout & Live Monitoring"]
```

---

## 4. Alignment With `agents-cli` Model Upgrades (`google-agents-cli-eval`)

When benchmarking a candidate model upgrade in an `agents-cli` ADK project:
- Lock your **code tests** (`unittest` / `pytest`) alongside an **evaluation dataset** (both `train` and held-out cases) so candidate model scores compare directly against your current production baseline on identical prompts.
- Run **`agents-cli eval run`** before and after swapping the model identifier to compare per-case scores across all metrics together (`multi_turn_task_success`, `hallucination`, `safety`, formatting code metrics).
- Measure **token counts and end-to-end latency** over multiple runs of a fixed prompt set (`promptTokenCount`, `candidatesTokenCount`, `thoughtsTokenCount`, and `cachedContentTokenCount`) to catch throughput or thinking-token cost shifts before cutting over live traffic.

---

## 5. Applying These Principles From Scratch in Any New Project

To turn model upgrades into predictable, low-risk engineering milestones in any new AI project:

1. **Record Production Baselines Before Upgrading:** Capture current metrics for task success, format pass rates, p95 latency, and token spend per conversation so every upgrade has clear pass/fail gates.
2. **Gate With Operational Prerequisites First:** Verify regional availability, required API features (caching, tuning, structured outputs), and projected token costs *before* running full evaluation suites.
3. **Require All Three Test Pillars Together:** Separate deterministic code integration CI, traffic load/SLO tests, and generative quality evaluations rather than assuming unit tests alone prove upgrade safety.
4. **Evaluate Output Quality Against Fixed Seeded + Holdout Sets:** Never compare old vs. new models on changing prompt sets; inspect both aggregate means and individual failing traces for style or schema regressions.
5. **Treat Every Upgrade as Controlled Release Rollout:** Keep old configurations easily revertible, deploy behind gradual traffic shifts paired with live monitoring alerts, and verify post-switch metrics match pre-release load and quality forecasts.
