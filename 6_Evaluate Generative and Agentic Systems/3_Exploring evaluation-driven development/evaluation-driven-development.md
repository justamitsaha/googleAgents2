# Exploring Evaluation-Driven Development (EDD)

## Purpose of This Document

This guide explains **Evaluation-Driven Development (EDD)** for generative and agentic AI systems—why traditional binary unit tests are not enough on their own, how evaluation rigor should evolve from prototype to production, and how an offline Python model in this lesson simulates all six lifecycle stages end to end.

## What This Document Covers

- **Why Probabilistic Systems Require EDD:** Avoiding the twin traps of over-engineering evaluations too early and relying on informal vibe checks too late.
- **The Six-Stage EDD Lifecycle:** Moving from business KPIs to technical metrics, prototyping with guardrails, pre-launch gating, hill climbing, and post-launch production feedback loops.
- **Shifting Evaluation Strategy Across Stages:** The three core transitions (qualitative to quantitative, component to system-level, offline simulation to online telemetry) and the Lifecycle Evaluation Matrix.
- **Architecture & End-to-End Walkthrough:** Mapping concepts directly to the lesson's specification, configuration, Python implementation, walkthrough demo, and Gherkin-aligned tests.
- **Local Verification & From-Scratch Adoption:** Offline test/demo commands and a reusable checklist for applying EDD in any new agent project.

---

## Why Evaluation-Driven Development Exists

Traditional software functions are deterministic: given input `X`, the function returns `Y` or raises an expected error, so binary pass/fail unit tests are sufficient. Generative and agentic systems behave differently—they interpret ambiguous user intent, select tools dynamically, coordinate subagents, and produce open-ended natural language.

Because agent behavior is probabilistic, teams frequently fall into one of two failure modes:

1. **Over-engineering evaluations too early:** Spending weeks curating large golden datasets and LLM-as-a-judge pipelines before proving that the chosen model and agent architecture can even handle the core task slows iteration to a crawl.
2. **Relying on informal "vibe checks" too late:** Tweaking prompts or routing instructions and spot-checking a few manual chats hides silent regressions in edge cases, human-handoff routing, or safety policy guardrails.

**Evaluation-Driven Development (EDD)** resolves both traps by treating evaluation as a continuous, quantitative discipline whose weight, scope, and automation adapt to each stage of maturity.

---

## The Six-Stage EDD Lifecycle

```mermaid
flowchart TB
    S1["1. Organizational Goals & KPIs"] --> S2["2. Map KPIs to Measurable Agent Metrics"]
    S2 --> S3["3. Design & Build: HITL vs Auto + Subagents + Vibe Checks"]
    S3 --> S4["4. Evaluate Pre-Launch Gate: Baseline + 100% Guardrails + Simulation"]
    S4 -->|Fail Gate| S5["5. Optimize & Hill Climb: Measure Deltas vs Baseline"]
    S5 --> S4
    S4 -->|Pass Gate + A/B CSAT| S6["6. Deploy & Monitor: Online Correction Telemetry + Sampled Audits"]
    S6 -->|Failure-Loop Feed| Golden[("Offline Golden Dataset")] -.-> S4
```

### Stage 1: Organizational Goals
Start with concrete business outcomes and Key Performance Indicators (KPIs) rather than model benchmarks. For an e-commerce customer-service chatbot, an organizational goal might be:
- Auto-resolve **30%** of return requests within **2 hours**.
- Maintain customer satisfaction (**CSAT >= 4.5 / 5.0**).

### Stage 2: Map KPIs to Agent Capabilities
Before picking arbitrary numerical cutoffs, translate business KPIs into measurable technical signals:
- **Return intent accuracy (`return_f1`):** Can the system correctly classify eligible vs. ineligible return requests?
- **Refund calculation accuracy (`refund_mae`):** How close is the computed refund amount to the policy amount (Mean Absolute Error)?
- **Human escalation quality (`handoff_precision`):** When the agent hands off to a support representative, was escalation actually warranted and routed properly?
- **Response quality (`helpfulness_score`):** Graded against a clear helpfulness rubric.
- **Safety and policy boundaries (`guardrail_pass_rate`):** Deterministic checks that enforce non-negotiable policy and safety invariants outside the LLM's judgment.

### Stage 3: Design and Build
Select base models, draft prompts, iterate subagent flows, decide where autonomy should be **automated vs. human-in-the-loop (HITL)** gated, add deterministic guardrails, and run fast informal **vibe checks** to verify basic feasibility.

### Stage 4: Evaluate (Baseline & Pre-Launch Gate)
Once the architecture stabilizes, build golden datasets, simulated multi-turn chats, and human-validated rubrics or autoraters. Capture a **baseline** measurement and enforce an explicit **pre-launch gate**:
- **100% pass rate on guardrails**, edge cases, and past regressions—a higher helpfulness score never compensates for breaking a guardrail.
- Minimum thresholds across all core capability metrics (`return_f1`, `refund_mae`, `handoff_precision`, `helpfulness_score`).

### Stage 5: Optimize and Hill Climb
When the baseline fails the pre-launch gate (or needs improvement), adjust prompts, routing triggers, models, or architectures. Measure **relative deltas** against the baseline (`candidate - baseline`) so improvements in one metric do not silently regress another. Validate user impact via **cohort A/B tests** (such as CSAT) before launch.

*(In live ADK projects managed with `google-agents-cli`, this iterative loop maps directly to running `agents-cli eval run`, inspecting per-case rationales in the results JSON, fixing the agent rather than lowering the bar, and verifying zero regressions across held-back cases.)*

### Stage 6: Deploy and Monitor
After launch, heavy per-request LLM judges are too slow and expensive for 100% live traffic. Instead:
- Track lightweight online telemetry—especially **human override / agent correction rates** (how often support reps overturn chatbot decisions).
- Run **sampled autoraters** paired with **weekly human calibration**.
- Feed tough real-world failure logs directly back into the **offline golden dataset** (deduplicated) so production surprises become permanent regression tests for Stage 4.

---

## Shifting Evaluation Strategy Across Stages

To avoid over-engineering early or under-testing late, EDD intentionally shifts across **three dimensions** as an agent matures:

1. **Qualitative Vibes -> Quantitative Metrics:** Early fast vibe checks validate basic feasibility; optimization and hill climbing require repeatable numeric scores so prompt edits do not silently break other flows.
2. **Component -> System-Level:** Early checks verify isolated tasks (such as extracting an order ID or calculating a 15% restocking fee); pre-launch gates evaluate orchestrated multi-agent pipelines end to end (routing + calculation + escalation).
3. **Offline Simulation -> Online Telemetry:** Pre-launch sandboxes afford heavy LLM-as-a-judge rubrics and human annotations; production relies on lightweight logged telemetry (`agent_correction_rate`) plus sampled audits with periodic human calibration.

### Lifecycle Evaluation Matrix

| Phase & Goal | Focus | Evaluators | Tools / Datasets |
|---|---|---|---|
| **Design** *(feasibility & agency)* | Model limits, architecture fit | Developers (manual/ad-hoc) | Vibe checks, informal queries |
| **Evaluate** *(readiness & baseline)* | Correctness, rubric quality, guardrails | Hybrid: humans + autoraters | Golden datasets, validated simulated chats & rubrics |
| **Optimize / Hill Climb** *(deltas & safety)* | Positive deltas vs. baseline, quality/cost/latency | Automated scripts & autoraters | Golden datasets, regression suites, simulated data |
| **Deploy & Monitor** *(drift & new edges)* | Telemetry, support overrides, usage drift | Live users, support reps, loggers | Sampled prod logs, alerts, surveys -> feedback loop |

---

## Architecture & End-to-End Walkthrough

This lesson implements an offline, standard-library simulation of an e-commerce refund/return chatbot moving through all six EDD stages.

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/eval-driven-development.md`](specs/eval-driven-development.md) — defines the Why, Mermaid architecture, pinned runtime assumptions, technical contracts, and 5 Gherkin acceptance scenarios.
- **Thresholds & KPI Config:** [`configs/prelaunch_plan.json`](configs/prelaunch_plan.json) — declares the organizational KPI (`target_csat: 4.5`, `target_auto_resolve_rate: 0.30`), pre-launch thresholds (`min_return_f1: 0.90`, `max_refund_mae: 0.50`, `min_handoff_precision: 0.90`, `min_helpfulness_score: 4.2`, `required_guardrail_pass_rate: 1.0`), and production alert threshold (`max_agent_correction_rate: 0.15`).
- **Core Lifecycle Engine:** [`edd_lifecycle.py`](edd_lifecycle.py)
- **End-to-End Walkthrough Demo:** [`edd_walkthrough_demo.py`](edd_walkthrough_demo.py)
- **Gherkin-Mapped Unit Tests:** [`tests/test_edd_lifecycle.py`](tests/test_edd_lifecycle.py)

### Code Walkthrough (`edd_lifecycle.py`)

1. **KPI-to-Capability Mapping (`KpiGoal`, `CapabilityMetricSpec`, `build_kpi_capability_plan`):**
   `build_kpi_capability_plan` translates a `KpiGoal` into five `CapabilityMetricSpec` records (`return_f1`, `refund_mae`, `handoff_precision`, `helpfulness_score`, and `guardrail_pass_rate`), tagging each with its `eval_scope` (`"component"` or `"system"`) and `evaluator_type` (`"autorater"`, `"heuristic"`, or `"guardrail_suite"`).
2. **Phase-Appropriate Evaluator Weight (`recommended_evaluator_strategy`):**
   Given `"design"`, `"evaluate"`, `"optimize"`, or `"deploy_monitor"`, returns the expected `mode`, `granularity`, `execution`, and boolean `heavy_llm_judge_per_event` (`False` for `"design"` and `"deploy_monitor"`, `True` for offline `"evaluate"` and `"optimize"`). Raises `ValueError` for unknown phases.
3. **Pre-Launch Gating (`EvaluationRunMetrics`, `GateOutcome`, `PreLaunchGate`):**
   `PreLaunchGate.evaluate` checks every run against `configs/prelaunch_plan.json`, verifying `guardrail_pass_rate >= 1.0` (by default) alongside all quality thresholds. Any failing condition appends a diagnostic message to `GateOutcome.blockers` and sets `ready_for_launch=False`.
4. **Hill Climbing & Regression Blocking (`compare_hill_climb`):**
   Computes run-to-run deltas (`return_f1_delta`, `refund_mae_delta`, `handoff_precision_delta`, `helpfulness_delta`, `guardrail_delta`) and blocks promotion (`accepted_hill_climb=False`) if guardrails fall below baseline or below `1.0`, or if `return_f1`, `refund_mae`, or `handoff_precision` regresses.
5. **Production Telemetry & Golden Feedback Loop (`ProductionInteractionLog`, `ProductionMonitor`):**
   `ProductionMonitor.analyze_telemetry` calculates `agent_correction_rate` (`overrides / total`), triggers `re_evaluate_alert` when `rate > max_correction_rate` (`0.15`), and collects interactions where a human rep overrode the bot or CSAT/escalation flagged an issue. `feed_failures_to_golden_set` appends only unseen failure IDs into the offline golden dataset.

### Walkthrough Trace (`edd_walkthrough_demo.py` & `tests/test_edd_lifecycle.py`)

Running [`edd_walkthrough_demo.py`](edd_walkthrough_demo.py) simulates the full progression:
- `baseline-v1` passes all 25 guardrails (`1.0`) but records `handoff_precision=0.72`, so `PreLaunchGate` rejects launch (`baseline_ready: false`, blocker `"handoff_precision 0.72 < 0.9"`).
- `tuned-v2` raises `handoff_precision` to `0.93` (`+0.21` delta) with zero regressions, passing both `compare_hill_climb` and `PreLaunchGate` (`tuned_ready: true`).
- Post-launch monitoring sees 2 overrides across 4 logs (`prod_correction_rate: 0.5 > 0.15`), fires `prod_re_evaluate_alert: true`, and appends `2` new production cases to the offline golden set (`offline_golden_total: 3`).

[`tests/test_edd_lifecycle.py`](tests/test_edd_lifecycle.py) maps 1-to-1 to the five Gherkin scenarios in [`specs/eval-driven-development.md`](specs/eval-driven-development.md) plus a smoke test for `run_demo()`.

---

## Local Verification

Run the offline unit test suite and walkthrough demo from inside this lesson directory (no network access or API keys required):

```powershell
python -m unittest discover -s tests -v
python edd_walkthrough_demo.py
```

---

## Applying These Principles From Scratch in Any New Project

1. **Write the KPI-to-Capability Map Before Prompting:** Record 1–2 business KPIs and translate each into specific system/component metrics (accuracy, latency/cost, escalation precision, and deterministic guardrails) in a versioned config file.
2. **Start Light in Design, Gate Strictly Before Launch:** Use rapid manual vibe checks while iterating architecture, then freeze a pre-launch gate config requiring a `1.0` pass rate on deterministic safety/policy guardrails before shipping.
3. **Require Regression-Free Hill Climbing:** Never ship a prompt or model swap based on a single improved average—compare candidate vs. baseline deltas per metric and reject any candidate that breaks a guardrail or regresses a core metric.
4. **Separate Offline Judges from Online Telemetry:** Run expensive multi-turn simulation and LLM-as-a-judge rubrics offline in CI/sandboxes (`agents-cli eval run`), and track lightweight signals in production (human overrides, escalations, sampled audits).
5. **Automate the Failure-to-Golden Loop:** Deduplicate production overrides and low-CSAT conversations into your offline golden dataset so every real-world edge case permanently strengthens future pre-launch gates.
