# Comparing Offline and Online Evaluation: The Quality Flywheel

## Purpose of This Document

This guide explains **why production agent teams pair isolated offline evaluation with live online monitoring**, what trade-offs separate the two environments, and how the **Five-Step Quality Flywheel** connects them into a continuous improvement loop—illustrated by an executable, zero-dependency Python reference model.

## What This Document Covers

- **Offline vs. Online Evaluation Trade-Offs:** Comparing environment, iteration speed, user risk, privacy/compliance control, infrastructure complexity, and blind spots across development and production.
- **Why Offline Gatekeeping Must Precede Live Traffic:** Preventing unverified builds from reaching A/B or shadow experiments.
- **The Five-Step Quality Flywheel:** Capturing live anomalies, sanitizing PII and deduplicating cases, enriching golden datasets, hill climbing offline, and verifying online A/B lift safely.
- **Architecture & End-to-End Walkthrough:** Mapping concepts directly to the lesson's specification, Python implementation, runnable demo, and Gherkin-aligned `unittest` suite.
- **Local Verification & From-Scratch Adoption:** Offline test/demo commands and a step-by-step checklist for implementing this flywheel in any new agent project.

---

## Why Neither Offline Nor Online Evaluation Works Alone

Evaluating an agent in only one environment leaves a structural blind spot:

- **Offline evaluation alone goes stale:** An offline golden dataset gives you a safe, fast sandbox to iterate on prompts, tools, and subagent flows. However, static test cases reflect what you *anticipated* before launch. Once real users interact with the agent, emergent phrasing, new edge cases, and shifting user behavior create **blind spots** that a static suite cannot catch, and offline metrics cannot directly measure real business KPIs like conversion rate.
- **Online evaluation alone is slow and risky:** Watching live production traffic reveals true KPIs and unexpected failures, but shipping untested changes straight to users risks harming customer experience. Live user feedback (such as thumbs up/down) is noisy and slow to reach statistical confidence, production logs often contain **personally identifiable information (PII)** subject to strict privacy/compliance access controls, and running live experiments requires A/B or shadow routing infrastructure.

A production-grade evaluation pipeline therefore **combines both environments**—always gating live experiments behind offline validation first, while feeding real-world failures back into offline suites.

| Dimension | Offline Evaluation *(Development)* | Online Evaluation *(Production)* |
|---|---|---|
| **Environment** | Isolated dev environment, golden/static datasets | Live production traffic, real-time telemetry, business KPIs |
| **Iteration speed & risk** | Fast, safe hill climbing on prompts/tools/flows without affecting users | Slow statistical feedback; live experiments risk harming users |
| **Data & infra complexity** | Strong compliance/privacy control; lightweight setup | Compliance/privacy access limits; needs A/B or shadow infra; noisy feedback *(thumbs up/down)* |
| **Blind spots** | Static datasets drift from real usage; cannot observe live conversions/emergent shifts | Discovers emergent failures and true business KPI impact *(e.g., conversion rate)* |

---

## The Five-Step Quality Flywheel

Offline evaluation drives safe **hill climbing**; online evaluation discovers **what must be fixed**. The Quality Flywheel links them in a closed loop:

1. **Capture new online failures:** Production telemetry and trajectory autoraters continuously watch for anomaly signals rather than waiting for manual bug reports. Common triggers include abnormally **long turn counts**, **low user sentiment**, **manual escalations** to human agents, explicit **thumbs-down** feedback, and **autorater flags**.
2. **Extract evaluation data:** Inspect flagged production traces and transform them into clean inputs/targets or targeted test cases—**sanitizing PII** (for example, redacting email addresses) and respecting compliance boundaries before any production data enters a developer dataset.
3. **Add to offline evaluation dataset:** Append the newly extracted edge cases into the offline golden dataset while **deduplicating** by failure signature so the suite grows cleanly with distinct real-world regressions rather than noisy repeats.
4. **Hill climb offline:** Re-run the enriched golden suite against the current production build (exposing its blind spot) and iterate on prompts, tools, or flows in isolation until the updated candidate clears the offline pass threshold. *(In live `google-agents-cli` projects, this corresponds to running `agents-cli eval run`, inspecting failing case rationales in the results JSON, fixing the agent without lowering the threshold, and verifying held-back cases pass.)*
5. **Deploy fix & monitor online:** Gate deployment on passing the offline evaluation first, then roll out via A/B or shadow infrastructure. Guard against premature decisions on noisy early feedback by waiting for a minimum sample size per arm, then verify that business KPIs improve (e.g., conversion lift) without regressions in escalations or autorater failure rates.

---

## Architecture & End-to-End Walkthrough

This lesson models the offline-to-online gate and all five steps of the Quality Flywheel in pure Python so you can inspect and test every boundary condition deterministically without live APIs or cloud infrastructure.

```mermaid
flowchart LR
    Gold[("Offline Golden Dataset")] --> Off["Offline Evaluation: Fast Safe Hill Climbing"]
    Off -->|"Fail Gate (PermissionError)"| Hill["Refine Prompts / Tools / Flows"] --> Off
    Off -->|"Pass Offline Gate"| Deploy["Deploy via A/B or Shadow"]
    Deploy --> On["Online Evaluation: Live Traffic Telemetry + KPIs + Thumbs"]
    On -->|"Step 1: Capture Failures"| Ext["Step 2: Sanitize PII & Extract Edge Cases"]
    Ext -->|"Step 3: Deduplicate & Enrich"| Gold
    On -->|"Step 5: Verify Sample Size, Lift & Zero Regression"| Conf["Stable Release"]
```

### Lesson File Map

- **Specification (Single Source of Truth):** [`specs/offline-online-flywheel.md`](specs/offline-online-flywheel.md) — defines the rationale, architecture, pinned Python runtime, data/component contracts, and 5 Gherkin acceptance scenarios.
- **Core Flywheel Implementation:** [`quality_flywheel.py`](quality_flywheel.py) — implements the data models (`GoldenCase`, `AgentBuild`, `OnlineTelemetryRecord`), the offline gate (`OfflineEvaluationGate`), and the flywheel engine (`QualityFlywheel`).
- **End-to-End Walkthrough Demo:** [`quality_flywheel_demo.py`](quality_flywheel_demo.py) — executes one full rotation of the 5-step flywheel and prints a structured JSON summary.
- **Gherkin-Aligned Unit Tests:** [`tests/test_quality_flywheel.py`](tests/test_quality_flywheel.py) — maps 1-to-1 to the 5 Gherkin scenarios plus a demo smoke test.

### How the Code Enforces Each Principle

1. **Offline Gatekeeping Before Rollout (`OfflineEvaluationGate` & `require_offline_pass_before_deploy`):**
   `OfflineEvaluationGate.evaluate` checks every `GoldenCase` in the suite against `build.supported_capabilities`, computing a 4-decimal `pass_rate` and verifying `pass_rate >= min_pass_rate` (default `0.90`). Calling `QualityFlywheel.require_offline_pass_before_deploy(report)` raises `PermissionError` whenever `passed` is `False`, ensuring an unverified candidate cannot reach A/B or shadow evaluation.
2. **Step 1 — Capturing Multi-Signal Online Failures (`capture_online_failures`):**
   `QualityFlywheel.capture_online_failures` flags any `OnlineTelemetryRecord` where `turn_count > max_normal_turns` (default `8`), `sentiment_score < min_healthy_sentiment` (default `-0.1`), `manual_escalation` is `True`, `thumbs_up is False` (note that `None` represents no feedback given and does not trigger), or `autorater_flagged` is `True`.
3. **Steps 2 & 3 — PII Redaction and Deduplication (`extract_and_add_to_offline`):**
   Before adding flagged sessions into the offline golden list, `extract_and_add_to_offline` skips any record whose `failure_signature` already exists in the golden set and scrubs email addresses using `_EMAIL_RE` (`[REDACTED_EMAIL]`). In [`quality_flywheel_demo.py`](quality_flywheel_demo.py), production session `prod-1` (`"Stack promo code VIP20? Email bob@cymbal.example"`) enters the golden set safely as `"Stack promo code VIP20? Email [REDACTED_EMAIL]"`.
4. **Step 4 — Exposing Blindspots and Hill Climbing Offline:**
   Initially `v1` (`{"standard_qa"}`) scores `1.0` on the static 2-case golden set. Once `prod-1`'s `promo_stack_bug` enriches the golden set to 3 cases, re-scoring `v1` drops its `pass_rate` to `0.6667`, blocking redeployment (`PermissionError`). Hill climbing offline produces `v2` (`{"standard_qa", "promo_stacking"}`), which scores `1.0` and clears the offline gate.
5. **Step 5 — Sample-Size Guarded Online A/B Verification (`verify_online_ab_rollout`):**
   With only `5` samples per arm (`< min_samples_per_arm=20`), `verify_online_ab_rollout` refuses to make a verdict and returns `status="collecting_traffic"` and `ready_to_decide=False`. Once `30` samples per arm accumulate (`v1` vs. `v2`), it computes `conversion_lift` (`0.3`) and `escalation_delta` (`-0.1667`), confirming `trt_conv > ctrl_conv` and `trt_esc <= ctrl_esc`, and returns `status="verified_winner"` with `deploy_treatment=True`.

---

## Local Verification

Run the offline unit test suite and the end-to-end flywheel demo directly inside this lesson directory (zero network calls or API keys required):

```powershell
python -m unittest discover -s tests -v
python quality_flywheel_demo.py
```

The test suite verifies all five Gherkin scenarios in [`tests/test_quality_flywheel.py`](tests/test_quality_flywheel.py) plus demo execution, and `quality_flywheel_demo.py` prints the JSON trace showing `v1` pass rate dropping from `1.0` to `0.6667`, `v2` climbing to `1.0`, early A/B returning `"collecting_traffic"`, and mature A/B returning `"verified_winner"`.

---

## Applying These Principles From Scratch in Any New Project

Use this checklist whenever setting up evaluation for a new generative or agentic system:

1. **Establish an Offline Gate First:** Create a starter golden dataset (even 5–10 core cases) and wire a deterministic CI check (for example, `agents-cli eval run --fail-under ...` or `OfflineEvaluationGate`) that blocks deployment whenever pass rates drop below your threshold.
2. **Instrument Lightweight Production Telemetry:** Log turn count, user sentiment, manual human escalations, explicit feedback (`thumbs_up`), and sampled autorater flags per session without running expensive per-request LLM judges on 100% of live traffic.
3. **Build a Sanitized Extraction Pipeline:** Automatically scrub PII (emails, phone numbers, account tokens) and deduplicate by `failure_signature` before any production trace is promoted into your offline golden dataset.
4. **Never Fix Live Without Reproducing Offline:** When production telemetry uncovers a new failure mode, add the sanitized case to the offline golden set *first* so the current build fails offline, then hill-climb your prompt, tool schema, or routing logic offline until all old and new cases pass.
5. **Enforce Sample-Size & Regression Guards on A/B Rollouts:** Roll out offline-approved builds via shadow or A/B traffic, ignore noisy early verdicts until `min_samples_per_arm` is reached, and require positive business KPI lift with zero regression in escalation or failure rates before promoting to 100% traffic.
