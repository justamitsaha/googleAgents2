# Enforcing Quotas and Rate Limits to Prevent Overruns

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Governance, tracking, and control`)
> **Lesson:** 16 — Enforcing quotas and rate limits to prevent overruns

## Purpose of This Document

An unbounded agentic loop or unexpected viral spike can burn through a monthly cloud budget in hours—long before a periodic finance email gets read. Preventing surprise overruns requires **defense in depth**, because no single cloud guardrail handles both instant per-minute spikes and multi-week budget drift cleanly. This guide explains how **Cloud Quotas** (preventive rate caps), **Budgets & Alerts** (actual and forecasted spend monitoring), and **Spend Caps** (near-real-time recoverable traffic pauses) complement each other—plus the operational trade-offs and failure-handling rules each control requires.

---

## What This Document Covers

1. **Defense-in-Depth Cost Guardrails:** Combining preventive **Cloud Quotas**, **Budgets & Pub/Sub Alerts**, and **Spend Caps** without triggering self-inflicted production outages.
2. **Cloud Quotas & Consumer Quota Overrides:** Capping `RPM` / `TPM` per project, handling HTTP `429` (`resource exhausted`) with backoff/retries, and sizing caps for **Cymbal Support**.
3. **Budgets, Forecast Alerts, and Graduated Pub/Sub Automation:** Scoping free per-workload budgets cleanly and avoiding reckless automated billing disablement.
4. **Spend Caps for Near-Real-Time Hard Enforcement:** Recoverable traffic pausing vs. billing delays—and verifying service availability upfront.
5. **Bridging to `agents-cli` & Applying From Scratch:** Configuring `RetryConfig` / `429` backoff in ADK 2.0, isolating project blast radius, and testing rate-limit behavior offline.

---

## 1. Layered Guardrails Against Runaway Agent Spend

Each cost-control primitive operates at a different time scale and enforces a different action:

```mermaid
flowchart TD
    Traffic["Incoming Agent Traffic"] --> Quota["Layer 1: Cloud Quotas (Per-Minute)\nConsumer Overrides on RPM / TPM"]
    Quota -->|"Exceeds RPM/TPM"| E429["HTTP 429 (Resource Exhausted)\nAgent Recovers via Exponential Backoff & Retries"]
    Quota -->|"Within Rate Cap"| Cap["Layer 2: Spend Cap (Near-Real-Time)\nPauses API Traffic at Limit; Auto-Resumes Later"]
    Cap --> Budget["Layer 3: Cloud Billing Budgets (Safety Net)\n50% / 90% / 100% Actual & 90% Forecasted Alerts"]
    Budget --> PubSub["Pub/Sub Graduated Responders\nAlert -> Throttle -> Sandbox Disable Billing"]
```

| Guardrail Layer | Time Horizon | Action When Crossed | Primary Strength | Key Risk / Limitation |
| :--- | :--- | :--- | :--- | :--- |
| **Cloud Quotas** *(Consumer Overrides)* | **Per minute** (`RPM` / `TPM`) | Rejects excess calls with **HTTP `429`** (`resource exhausted`). | Immediate ceiling on runaway loops and noisy neighbors inside shared projects. | Blunt threshold—too low breaks legitimate traffic peaks unless paired with client backoff/retries. |
| **Budgets & Alerts** | **Billing cycle** *(periodic actual + forecast)* | Emits notifications (e.g., email / Slack / **Pub/Sub**) at `50%`, `90%`, `100%`. | Free (up to `50,000` budgets/account); catches subtle drift early via **forecasted `90%`** warnings. | **Not a real-time control plane**—fast fan-out loops can overspend between billing ticks; disabling billing shuts down *all* project resources. |
| **Spend Caps** | **Near real-time** | Actively **pauses API traffic** at threshold, resuming when condition clears. | Closes the latency gap between fast fan-out and periodic budget alerts without destroying resources. | Disruptive to live users when triggered; **not yet available across all Google Cloud services**. |

---

## 2. Quotas and Rate Limits (`Cloud Quotas`)

**Cloud Quotas** is your most direct preventive guardrail, managed through the **Cloud Quotas dashboard** or **Cloud Quotas API** to inspect utilization, configure quota alerts, and request adjustments across Google Cloud services.

### Consumer Quota Overrides
Rather than leaving default project ceilings untouched, apply **consumer quota overrides** to lower a project's **requests-per-minute (RPM)** or **tokens-per-minute (TPM)** cap to match your intentional budget:
- Puts a hard ceiling on **per-minute spend** for a given cloud resource inside that project.
- Protects **shared projects** where a single misbehaving agent could otherwise starve sibling workloads or spike the bill.

### Sizing Carefully & Handling HTTP `429`
Quotas are intentionally imprecise: set them too tight and normal peak traffic fails; set them too loose and runaway loops still burn substantial spend before throttling.
- **Cymbal Support sizing rule:** Set per-minute caps comfortably **above** normal daytime peaks so genuine shoppers stay unaffected, yet tight enough to stop an infinite tool loop cleanly.
- **Mandatory retry hygiene:** When peak traffic triggers an HTTP **`429` (`resource exhausted`)** response, your agent runtime **must handle `429` gracefully with exponential backoff and retries** rather than crashing user conversations.

---

## 3. Budgets, Forecast Alerts, and Graduated Automation

Cloud Billing **Budgets** evaluate **actual spend** and/or **forecasted spend** against percentage thresholds (defaulting to **`50%`**, **`90%`**, and **`100%`**):

- **Catch anomalies early with forecasted alerts:** A **forecasted `90%` alert** warns you *before* the money is actually spent when trajectory slope indicates an overrun later in the month.
- **Scope narrowly per workload:** Because budgets are **free** (up to **50,000 per billing account**), create dedicated per-project, per-folder, and service-filtered budgets (for example, scoped strictly to Gemini platform / Agent Runtime) instead of one vague account-wide bucket.
- **Graduate automated **Pub/Sub** reactions:** Streaming budget events to **Pub/Sub** lets automation respond automatically—**alert engineering channels first, throttle non-critical batch workloads next, and reserve `disable billing` strictly for development sandboxes or genuine emergencies** (because disabling billing turns off *every* cloud resource in the project, causing a full outage).

---

## 4. Spend Caps for Hard-Stop Enforcement

Where a passive budget only sends notifications, a **Spend Cap** actively **pauses API traffic** once spend hits the configured ceiling and **resumes automatically** once the condition clears. Because it acts near the moment of overspend rather than hours later, it prevents rapid agent fan-out loops from outpacing periodic budget checks—while acting as a **recoverable circuit breaker** instead of tearing down project infrastructure.

Keep two strict operational rules in mind before depending on Spend Caps:
1. **Confirm service & project availability first:** Spend Caps are **not yet available across every Google Cloud service**—verify exact support for every API your agent relies on before baking it into production governance.
2. **Treat production Spend Caps as a generous last-resort emergency brake:** Because pausing API traffic interrupts live users immediately, set tight Spend Caps in **dev/sandbox environments** and keep production thresholds comfortably above expected peaks.

---

## 5. Bridging Governance to `agents-cli` & ADK 2.0

These cloud guardrails align directly with resilient ADK 2.0 and `agents-cli` operational practices:
- **Resilient `429` backoff inside ADK `Workflow` nodes (`google-agents-cli-adk-code`):** Configure explicit `RetryConfig` (`max_attempts`, backoff) on `FunctionNode` / tool calls and surface clean user-facing fallback responses if retries exhaust under a quota or Spend Cap pause rather than crashing sessions.
- **Isolating environments cleanly (`google-agents-cli-deploy`):** Deploy sandbox, staging, and production workloads in **separate Google Cloud projects** (with Terraform-managed IAM and project boundaries) so aggressive sandbox Spend Caps, low quota overrides, and emergency billing triggers never endanger live production traffic.

---

## 6. Applying These Principles From Scratch in Any New Project

Establish layered spend governance from project setup so no bug or test script creates a surprise bill:

1. **Separate Sandbox vs. Production Billing Projects From Day One:**
   - Isolate developer sandboxes into dedicated projects equipped with tighter **consumer quota overrides** and **Spend Caps / automated Pub/Sub sandbox stops**, keeping production protected by higher headroom and graduated alerts.
2. **Specify Rate-Limit & `429` Degraded-Mode Behavior in SDD / Gherkin Specs:**
   - Document `Given / When / Then` acceptance scenarios specifying backoff/retry behavior and graceful fallback UI responses whenever upstream model APIs return `429` (`resource exhausted`) or Spend Cap pauses.
3. **Provision One Per-Workload Budget With Forecasted Thresholds (`50%`, `90%` Forecast, `100%`):**
   - Filter every new agent deployment's budget strictly by project + service so anomalous loops, missing caches, or unthrottled batch runs surface within hours—before month-end.
4. **Verify Backoff, Retry Ceilings & Pub/Sub Budget Handlers Offline With `unittest`:**
   - Write offline `unittest` tests mocking `429` HTTP responses, exponential backoff limits, and Pub/Sub budget-threshold payload parsers (`alert` vs. `throttle` actions) so safety controls work deterministically without firing live over-quota traffic.
