# Alert on Quality Drift

## Purpose of This Document

An online monitor scores live production traffic and renders time-series charts on your dashboard, yet **dashboards alone are passive**—if nobody is watching when a prompt regression or tool failure hits, quality degrades silently until customers complain. This guide explains the **three ways to create quality alerts** (`Recommended Alerts` for broad coverage, per-monitor templates for targeted SLAs, and `gcloud`/Terraform policies for version-controlled alerting), how to wire **Notification Channels** cleanly so incidents reach responders rather than sitting unseen, and how alerts close the observability loop back to failing conversation traces.

## What This Document Covers

1. **Why Quality Alerts Turn Passive Charts Into Active Protection:** Bridging live monitor scores and incident response.
2. **Three Paths to Create a Quality Alert:** Choosing between **Broad Coverage**, **Targeted Control**, and **Version-Controlled Policy**.
3. **Connecting Notification Channels & Managing Policies:** Wiring Slack, email, or Pub/Sub (`Publisher/Subscriber`), avoiding silent incident-only traps, and managing policies under `Monitoring > Alerting > Policies`.
4. **End-to-End Flow (`Monitor -> Dashboard -> Alert -> Per-Trace Review`):** Tracing an alert back to its originating monitor labels and failing conversation.
5. **Applying These Principles From Scratch in Any New Project:** Actionable steps to implement owner-assigned, version-controlled quality alerts via `agents-cli` observability practices.

---

## 1. Why Automated Quality Alerts Matter

Online monitoring scores (`aiplatform.googleapis.com/online_evaluator/scores`) track how live interactions perform against metrics such as `Safety`, `Agent Hallucination`, or `Agent Multi-Turn Task Success`. Converting those scores into **Cloud Monitoring alert policies** removes human polling delays: the moment a metric crosses an agreed threshold, Cloud Monitoring opens an incident tagged with the originating monitor labels and dispatches an alert.

---

## 2. Three Ways to Create a Quality Alert

Pick the authoring path that fits your rollout maturity and control requirements:

| Approach | Where to Configure | Scope & Best Use Case |
| :--- | :--- | :--- |
| **1. Broad Coverage** | **Agent `Dashboard` tab -> `Evaluation` subsection -> `Recommended Alerts`** | Enables **`Online Monitor - Low evaluation score`** across *all* active monitors at once—ideal as an instant baseline safety net. |
| **2. Targeted Control** | **Single Monitor row -> `Create alert policy`** | Provides one template *per metric* on that monitor—ideal for tighter thresholds on high-signal metrics like `task_success`. |
| **3. Version-Controlled Policy** | **`gcloud` CLI / Terraform / Cloud Monitoring API** | Stores alert definitions in Git (`google_monitoring_alert_policy` or `gcloud monitoring policies create --policy-from-file`) for repeatable staging and production rollouts. |

> **Practical Pattern:** Start with **Recommended Alerts** for baseline coverage across all monitors, then layer a targeted per-monitor policy (or IaC rule) on critical task-success and safety thresholds where tighter SLAs apply.

```mermaid
flowchart TB
    Scores["Online Monitor Scores\n(aiplatform.googleapis.com/online_evaluator/scores)"] --> Choose{"Alert Authoring Strategy"}
    Choose -->|"Broad Baseline"| Rec["Dashboard -> Evaluation -> Recommended Alerts\n(Online Monitor - Low evaluation score)"]
    Choose -->|"Strict Per-Metric SLA"| PerMon["Monitor Row -> Create Alert Policy\n(Per-Metric Template, e.g., task_success)"]
    Choose -->|"GitOps / Repeatable"| IaC["gcloud CLI / Terraform\n(--policy-from-file / google_monitoring_alert_policy)"]

    Rec & PerMon & IaC --> Policy["Policy in Monitoring > Alerting > Policies"]
    Policy --> Chan{"Notification Channels Enabled?"}
    Chan -->|"No"| Silent["Incident Recorded Only\n(Nobody Notified!)"]
    Chan -->|"Yes (Slack / Email / Pub/Sub)"| Notify["Team Alerted with Monitor Labels\n-> Trace Back to Exact Failing Conversations"]
```

---

## 3. Connecting Notification Channels & Managing Incidents

Selecting an alert template is only half the setup—an unrouted policy cannot wake anyone up:

1. **Attach Notification Channels explicitly:** Inside the alert setup, enable **Notification Channels** and bind targets such as **Slack**, **email**, or **Publisher/Subscriber (`Pub/Sub`)** (for example, `gcloud beta monitoring channels create --display-name="Agent on-call" --type=email --channel-labels=email_address=oncall@example.com`).
   - **Avoid the silent-policy trap:** If you leave notification channels disabled, Cloud Monitoring still opens incidents internally on the console—*but notifies nobody*.
2. **Preserve Monitor Labels for Instant Root-Cause Links:** Each triggered incident retains originating monitor labels (such as `evaluation_metric_name`), letting responders jump directly from the alert straight to the exact monitor traffic and per-trace `Evaluation` view that triggered the drop.
3. **Operate Policies Centrally (`Monitoring > Alerting > Policies`):** After creation, every policy appears under **`Monitoring > Alerting > Policies`**, where teams can enable, disable, silence, or refine thresholds without recreating monitors.

---

## 4. Putting Observability Together (& Closing the Next Step)

Together, live monitoring completes four operational layers:
1. **Online Monitors** sample and score live traffic.
2. **Evaluation Dashboard & Per-Trace Views** reveal trend dips and exact failing turns.
3. **Quality Alert Policies + Notification Channels** notify owners automatically when drift crosses thresholds.
4. **Incident Response & Failure Clustering** *(next stage)* groups recurring failures behind a drop, backtracks each cluster to its root turn, turns verified cases into offline regressions, and validates fixes post-redeploy.

---

## 5. Applying These Principles From Scratch in Any New Project

To wire reliable, non-noisy quality alerts in any new agent repository:

1. **Align Alert Bars With Offline Eval Thresholds:** Trigger online alerts on `aiplatform.googleapis.com/online_evaluator/scores` (filtered by `evaluation_metric_name`) at the same pass threshold agreed in your offline eval config so dev and prod share one quality standard.
2. **Layer Broad Baseline + Targeted Critical Alerts:** Enable `Recommended Alerts` across all monitors first, then add stricter per-metric rules for `multi_turn_task_success` or `safety`.
3. **Check `gcloud monitoring policies list` Before Launch:** Confirm every policy has active `notificationChannels` (email, Slack, or Pub/Sub)—never rely on unrouted incidents.
4. **Put Owner + First Action Inside Alert `documentation`:** Write who owns the alert and the exact `Traces` / `Logs Explorer` / BigQuery query to run first so notifications drive immediate triage rather than alert fatigue.
5. **Version-Control Production Alerting Under Terraform:** Check `google_monitoring_alert_policy` resources into Git so staging and production stay identical across deployments.
