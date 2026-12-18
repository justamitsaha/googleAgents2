# Read Production Quality in the Dashboard

## Purpose of This Document

An online monitor continuously writes scores in the background, but raw numbers only drive improvements once you can spot **when** quality starts slipping and understand **why** a specific live conversation scored poorly. This guide explains how to track production quality trends over time in your deployed agent's **Dashboard** tab (`Evaluation` subsection) and drill straight down into a single trace's **`Evaluation` tab** to separate genuine agent regressions from judge noise and trace the exact failing turn.

## What This Document Covers

1. **Why Time-Series Monitoring Needs Turn-Level Drill-Down:** Moving from aggregate drift detection to concrete root causes before users complain.
2. **Track Scores Over Time (`Dashboard -> Evaluation`):** Reading metric lines per online monitor (`response quality`, `safety`, `hallucination`, `tool use quality`), recognizing the zero-state coverage prompt, and spotting trend dips.
3. **Inspect Single-Trace Results & Rationale (`Traces -> Evaluation Tab`):** Using one unified trace inspection panel across both live monitoring and offline runs to verify real failures vs. noise.
4. **Closing the Production Quality Loop (`google-agents-cli-observability`):** Verifying post-redeploy fixes and feeding confirmed production failures into regression datasets.
5. **Applying These Principles From Scratch in Any New Project:** Practical steps to ship unified, actionable quality dashboards in any new agent system.

---

## 1. Why Trend Charts & Single-Trace Rationales Must Connect

HTTP `200` error dashboards miss silent quality degradation—an agent can return fluent, low-latency responses that quietly hallucinate facts or skip required tool checks.

Separating **aggregate time-series trends** from **per-trace judge verdicts** solves both sides of triage cleanly:
- **Aggregate dashboard trends** highlight *when* quality dropped across cohorts and monitors without reading every transcript manually.
- **Per-trace verdicts and rationales** explain *why* one conversation scored low and identify the *exact turn* involved—using the **exact same interface** teams already know from offline evaluations.

```mermaid
flowchart TB
    Dash["Deployed Agent -> Dashboard Tab\nEvaluation Subsection"] --> HasMon{"Active Online Monitor?"}
    HasMon -->|"No (Zero State)"| Gap["Coverage Gap Flagged\nPrompt to Start Monitoring"]
    HasMon -->|"Yes"| Chart["Time-Series Lines (One Line per Monitor)\nResponse Quality | Safety | Hallucination | Tool Use"]
    Chart -->|"Metric Line Dips\n(Points to Rollout / Window)"| Traces["Open Traces Tab\nSelect Session or Trace"]
    Traces --> EvalTab["Trace Detail Panel -> Evaluation Tab\n(Same UI as Offline Runs)"]
    EvalTab --> Judge{"Confirm Cause via Score + Rationale"}
    Judge -->|"Judge Noise / Misaligned Metric"| TuneEval["Refine Rubric or Metric Config"]
    Judge -->|"Real Agent Failure at Named Turn"| FixLoop["Fix Agent + Promote Trace to Offline Eval Set\nVerify Only Post-Redeploy Traffic"]
```

---

## 2. Track Scores Over Time in the Evaluation Dashboard

Open your deployed agent's **Dashboard** tab and locate its **Evaluation** subsection:

- **One trend line per active monitor:** Charts each configured metric (**response quality**, **safety**, **hallucination**, **tool use quality**, etc.) across the timeframe you select, displaying one distinct line per active online monitor so monitors remain easy to compare.
- **Zero-state coverage alert:** When no online monitor is running for the agent, the Evaluation subsection displays an intentional zero state flagging the monitoring gap and prompting you to start monitoring.
- **Reading the primary signal:** Watch for a **dip in a metric line**—that inflection narrows your investigation directly to the deployment change (`service_version` / prompt revision) or traffic window that introduced the regression.

---

## 3. Inspect Evaluation Results for a Single Trace

Once a metric line dips, drop from the aggregate trend chart down into a single live conversation:

1. Navigate to the agent's **`Traces` tab** and open a session or trace from the affected time window (or use `View traces` from the monitor row).
2. Open the **`Evaluation` tab** inside the trace detail panel.
3. Inspect two pieces of evidence for that specific conversation:
   - **Per-metric scores:** See which dimension (`hallucination`, `safety`, `tool use quality`, `response quality`) triggered the drop.
   - **Natural-language rationale:** Confirm whether the low dashboard score reflects genuine misbehavior or evaluator noise. Crucially, the rationale **names the specific turn** behind the score, linking the aggregate trend dip straight back to the failing interaction.

Because this **`Evaluation` tab** in the trace detail panel is the exact same view used after offline runs, engineers apply one consistent debugging workflow across pre-release experiments and live production telemetry.

---

## 4. Closing the Loop in Production (`google-agents-cli-observability`)

Spotting a dip and confirming the offending turn is complete only when the loop prevents recurrence:
- **Re-use identical metrics offline and online:** Run the same core metrics (`response quality`, `safety`, `hallucination`, `tool use quality`) in offline experiments and online monitors so pre-deploy and live dashboard trends stay directly comparable.
- **Verify fixes strictly on post-redeploy traffic:** Tag deployments (`OTEL_RESOURCE_ATTRIBUTES=service.version=<commit>`) or filter by the redeploy timestamp so recovery checks measure only new conversations started *after* your fix went live.
- **Promote confirmed dips into regression cases:** Sanitize any PII/credentials from verified low-scoring traces and add them to your offline evaluation dataset so the bug fails fast in CI/offline runs before any future deploy.

---

## 5. Applying These Principles From Scratch in Any New Project

To make production quality observable and fast to triage in any new agent application:

1. **Expose a Unified Per-Trace Evaluation View Across Dev and Prod:** Render offline run scores and live monitor verdicts inside the same trace detail schema so engineers never switch mental models between testing and operations.
2. **Surface Active Monitor Gaps Explicitly:** Make unmonitored deployments show an unmistakable zero-state prompt instead of silent blank charts so missing coverage is noticed immediately.
3. **Tag Every Deploy Version on Telemetry (`service.version`):** Attach release versions to emitted traces and spans so every dashboard dip maps immediately to the commit or config edit that caused it.
4. **Require Turn-Level Rationales on Quality Alerts:** Configure judge outputs to cite the specific turn and reasoning behind low scores so responders distinguish real defects from noisy rubric verdicts within seconds.
5. **Turn Confirmed Production Dips Into Regression Tests:** Whenever trace inspection confirms a genuine regression, convert that redacted conversation into an offline eval case and re-verify before redeploying.
