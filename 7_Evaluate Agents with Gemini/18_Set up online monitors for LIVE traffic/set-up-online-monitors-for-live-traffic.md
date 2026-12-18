# Set Up Online Monitors for LIVE Traffic

## Purpose of This Document

Offline evaluations test your agent before release, but real users continuously introduce new intents, edge cases, and subtle prompt or tool drift after launch. This guide explains **why** scheduled **Online Monitors** bridge that gap—sampling live production traces to catch falling quality scores before they become support escalations—and walks through creating a monitor with **trace filters and sampling caps**, **troubleshooting empty monitors** across Cloud Trace and `OnlineEvaluator` logs, and **operating long-lived monitors** with alerts and incident controls.

## What This Document Covers

1. **Why Online Monitoring Complements Offline Evaluations:** Detecting post-deployment drift continuously under cost-bounded sampling.
2. **Creating an Online Monitor (`New monitor` Workflow):** Configuring trace filters (`Initial Inspection`), evaluation metrics, sampling/caps, and admin access control.
3. **Verifying & Troubleshooting an Empty Monitor:** Checking `gen_ai.*` telemetry attributes in Cloud Trace, re-testing filters, and reading `OnlineEvaluator` errors in Cloud Logging.
4. **Operating Monitors & Wiring Quality Alerts:** Using `Pause` / `Resume`, `Duplicate`, `Create alert policy` (`aiplatform.googleapis.com/online_evaluator/scores`), and `View traces`.
5. **Applying These Principles From Scratch in Any New Project:** Practical steps to launch safe, cost-controlled, actionable production quality monitoring.

---

## 1. Why Online Monitoring Matters for LIVE Traffic

Most problematic LLM answers—such as subtle hallucinations, missed clarifications, or broken tool choices—still return HTTP `200 OK` without throwing exceptions. An **online monitor** runs a recurring background loop that queries a sample of live traces from **Cloud Trace** and **Cloud Logging**, evaluates them with your chosen metrics, and graphs quality scores over time so teams catch quality drift early.

---

## 2. Creating an Online Monitor (`New monitor` Form)

On the **Evaluation page -> `Online monitors` tab**, the **New monitor** wizard has three configuration sections:

| Form Section | What You Configure | Key Safeguard / Best Practice |
| :--- | :--- | :--- |
| **1. Filter traces** | Choose the deployed **Agent engine** runtime in Gemini and either include all traces or narrow with predicates (e.g., `duration > 2` or token usage). | Preview matches using the **Initial Inspection** timeframe before saving so overly narrow filters are caught immediately. |
| **2. Evaluation metric** | Attach quality metrics such as `Safety` or `Agent Multi-Turn Task Success`. | Match metric scope to trace payload (single-turn vs. multi-turn sessions). |
| **3. Sampling and schedule** | Define a **sampling percentage** plus a **maximum samples per run** cap. | **Primary cost control:** Scoring 100% of live traffic is expensive; sample a steady fraction bounded by a hard per-run cap. |

> **Security & Governance:** A monitor executes as an **`OnlineEvaluator`** resource under the project service account, and any user permitted to create one can attach it to any agent in that project. Restrict monitor creation permissions strictly to authorized admins.

```mermaid
flowchart TB
    Prod["LIVE Agent Traffic\n(Cloud Trace + Cloud Logging)"] --> Mon["Scheduled OnlineEvaluator\nFilter Traces + Sampling % + Max Cap"]
    Mon --> HasScores{"Are Scores Appearing?"}
    HasScores -->|"No (Empty Monitor)"| C1["1. Inspect Cloud Trace Span\nCheck gen_ai.agent.name & gen_ai.conversation.id\n+ inference input/output messages"]
    C1 --> C2["2. Re-check Initial Inspection Filter\nEnsure predicates match live traffic"]
    C2 --> C3["3. Query Logs Explorer\nresource = OnlineEvaluator, severity = Error\nInspect error.type & error.message"]
    HasScores -->|"Yes (Scores Flowing)"| Ops["Operate Monitor Lifecycle\nPause / Resume | Duplicate | View traces | Alert Policy"]
```

---

## 3. Verifying & Troubleshooting an Empty Monitor

Never assume an empty monitoring chart means zero quality issues—an unscored monitor usually reflects a **telemetry contract gap** or an **overly narrow filter**. Isolate the cause in three checks:

1. **Verify Required LIVE Telemetry Attributes (Cloud Trace):**
   Open a live trace in **Cloud Trace** and confirm both records carry the exact attributes Gemini reads:
   - **`invoke_agent` span:** must include `gen_ai.agent.name` and `gen_ai.conversation.id`.
   - **Inference event:** must include `gen_ai.input.messages` and `gen_ai.output.messages`.
2. **Re-check the Filter (`Initial Inspection`):**
   Test your filter predicates against recent traffic windows; overly restrictive duration, engine ID, or token filters are the most frequent reason monitors match zero traces.
3. **Inspect `OnlineEvaluator` Logs (`Logs Explorer`):**
   Monitors record execution failures in **Cloud Logging**:
   - Filter to resource type **`OnlineEvaluator`** and set **`severity = Error`**.
   - Narrow down further using `resource.labels.online_evaluator`, `labels.trace`, or `labels.reasoning_engine_id`.
   - Read **`error.type`** and **`error.message`** to pinpoint configuration faults such as a metric with a mismatched or invalid score range.

---

## 4. Operating a Long-Lived Monitor Over Time

Because an online monitor is a persistent production resource rather than a one-shot job, each row under **Online monitors -> `More options`** exposes four operational actions:

| Control | Purpose | Operational Tip |
| :--- | :--- | :--- |
| **`Pause` / `Resume`** | Temporarily suspends scheduled evaluation without losing filters or metrics, then restarts later. | Pause monitors during noisy incidents or planned rollouts so evaluation spend isn't wasted on known degraded traffic. |
| **`Duplicate`** | Clones an existing monitor with prefilled settings. | Ideal when shipping a new agent version—always review cloned filter predicates so old version/filter criteria aren't copied unintentionally. |
| **`Create alert policy`** | Links a Cloud Monitoring alert when quality scores drop below an agreed threshold. | Online evaluator scores export via `aiplatform.googleapis.com/online_evaluator/scores` (labeled by `evaluation_metric_name`). Attach a notification channel, explicit owner, and remediation query/action. |
| **`View traces`** | Opens the exact sampled traffic evaluated by that monitor inside the **Traces** tab. | Jump straight into low-scoring conversations, verify root-cause spans, and promote confirmed failures into sanitized offline regression eval cases. |

---

## 5. Applying These Principles From Scratch in Any New Project

To launch dependable, cost-bounded live quality monitoring in any new agent service:

1. **Validate `gen_ai.*` Span & Message Attributes Before Enabling Monitors:** Verify in staging traces that `gen_ai.agent.name`, `gen_ai.conversation.id`, `gen_ai.input.messages`, and `gen_ai.output.messages` are populated so `OnlineEvaluator` never runs blind.
2. **Always Preview with `Initial Inspection` & Cap Sampling:** Combine a low sampling percentage with an explicit `max samples per run` cap so monitoring cost never scales linearly with traffic spikes.
3. **Restrict Monitor Creation Privileges:** Treat `OnlineEvaluator` creation as an admin operation since it runs under the project service account across project agents.
4. **Make Every Quality Alert Actionable:** When creating alert policies over `aiplatform.googleapis.com/online_evaluator/scores`, name a concrete team owner, notification channel, and the `Traces` / `Logs Explorer` command or link for first-response triage.
5. **Close the Production Quality Loop:** Regularly use **`View traces`** on low-scoring samples, sanitize confirmed failures, and add them as permanent regression test cases to your offline dataset so every production fix stays verified before future redeploys.
