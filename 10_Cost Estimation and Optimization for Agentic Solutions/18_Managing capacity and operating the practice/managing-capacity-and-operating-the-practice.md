# Managing Capacity and Operating the Practice

> **Module:** 10 — Cost Estimation and Optimization for Agentic Solutions (`Governance, tracking, and control`)
> **Lesson:** 18 — Managing capacity and operating the practice

## Purpose of This Document

Launching an agent with a well-estimated budget is only the beginning. Traffic distributions drift, prompts grow more complex, seasonality spikes demand, and newer Gemini models shift throughput-per-GSU ratios—meaning a one-time Provisioned Throughput sizing or optimization pass quickly goes stale into either **idle capacity waste** or **unexpected on-demand overflow**. This guide explains how to keep reservations right-sized after deployment using **`X-Vertex-AI-LLM-Request-Type`** routing controls, how to measure **unit economics (`cost per resolved ticket`)** cleanly against business outcomes, and how to sustain efficiency over time through the **FinOps Inform–Optimize–Operate** loop.

---

## What This Document Covers

1. **Post-Deployment Provisioned Throughput Management:** Avoiding idle GSU waste vs. on-demand spillover, planning ahead of renewal asymmetry, and controlling overflow per request with **`X-Vertex-AI-LLM-Request-Type`** (`"dedicated"` vs. `"shared"` vs. default spillover).
2. **Unit Economics Over Raw Spend (`Cost per Resolved Ticket`):** Dividing reconciled billing totals by business outcomes so volume growth doesn't trigger false alarms—and false-economy regressions surface immediately.
3. **The Continuous FinOps `Inform–Optimize–Operate` Loop:** Turning cost management from a launch event into lightweight recurring team operations.
4. **Course Takeaways (`Cost is a design choice`, `Govern before you grow`, `The continuous loop`):** Bridging ongoing capacity & FinOps governance to `agents-cli` and new project setups.

---

## 1. Revisiting Provisioned Throughput Post-Deployment

A pre-launch Provisioned Throughput (PT) commitment is only a forecast. Over weeks in production, actual traffic shape changes, prompt/context lengths evolve, seasonal peaks hit, and model upgrades shift throughput-per-GSU ratios. Treating PT as *"set once and forget"* fails in two directions:
- **Over-provisioned (`Waste`):** Paying around the clock for **idle GSUs**.
- **Under-provisioned (`Overspend`):** Persistent overflow spilling onto variable on-demand PayGo rates.

**Operating practice:** Monitor **actual vs. reserved consumption in Cloud Monitoring** continuously—especially during the first weeks post-launch—and treat **every renewal boundary** as an intentional resize checkpoint anchored to empirical usage percentiles (reserving for steady baseline utilization while letting short spikes spill to PayGo). Remember the **adjustment asymmetry**: scaling GSUs *up* applies rapidly, whereas scaling *down* typically takes effect **only at term renewal**, so plan reductions well ahead of renewal dates.

### Per-Request Overflow Control: `X-Vertex-AI-LLM-Request-Type`

| Request Header Value | Traffic Routing Behavior When Reserved GSUs Are Active | When to Use It |
| :--- | :--- | :--- |
| **Default *(header omitted)*** | Uses PT first; overflow automatically spills onto **Standard PayGo** per-token billing. | Live customer chat (`Cymbal Support`) where availability and UX outweigh strict cap stops. |
| **`X-Vertex-AI-LLM-Request-Type: "dedicated"`** | Traffic stays **strictly inside the reservation** and returns **HTTP `429`** once GSUs saturate. | Workloads requiring a strict zero-overflow cost ceiling. |
| **`X-Vertex-AI-LLM-Request-Type: "shared"`** | **Bypasses** the reservation completely and routes straight to on-demand **PayGo**. | Secondary/experimental or burst traffic you never want competing for reserved GSUs. |

---

## 2. Unit Economics: Connecting Spend to Business Value

Total monthly cloud spend rises whenever adoption grows—making raw invoice totals an ambiguous health signal on their own. **Unit economics** fixes this by dividing total solution cost by a concrete unit of delivered business value (such as `cost per request`, `cost per agent execution`, or **`cost per resolved ticket`**).

For **Cymbal Support**, track **`cost per resolved ticket`** cleanly over matching time windows:

```text
cost_per_resolved_ticket = (monthly Gemini platform spend from BigQuery Billing Export) ÷ (resolved_tickets custom metric)
```

Plot this ratio in **Data Studio / Looker Studio** to monitor the unit trend rather than reacting to aggregate bill growth alone:
- **Healthy scaling:** Total spend rises alongside ticket volume while **`cost per resolved ticket` stays flat or drops**.
- **Hidden regression detection:** Suppose a prompt edit or model downgrade trims raw token spend *yet causes more customers to fail self-service and escalate to human specialists*. Total model token cost falls—but **`cost per resolved ticket` climbs**, exposing the false economy immediately.

---

## 3. The FinOps `Inform–Optimize–Operate` Loop

Because pricing models, Gemini capabilities, and user traffic evolve continuously, one-time launch optimizations decay quickly. Sustain efficiency with a lightweight recurring **FinOps Inform–Optimize–Operate** cadence:

```mermaid
flowchart LR
    Inform["1. INFORM\n(Budgets, BigQuery Billing Exports,\nAI Cost Summary Agent, Unit KPIs)"] --> Optimize["2. OPTIMIZE\n(Data-Driven Tier Routing, Caching,\nRAG Pruning & Fan-Out Caps)"]
    Optimize --> Operate["3. OPERATE\n(Budget Ownership, Quick Reviews,\nQuotas, Spend Caps & Resize Cadence)"]
    Operate --> Inform
```

| Phase | Core Activities | Google Cloud Enablers |
| :--- | :--- | :--- |
| **1. Inform** | Establish clear spend visibility and link infrastructure dollars to business outcomes. | Cloud Billing BigQuery exports (`Standard`/`Detailed`/`FOCUS`), **AI Cost Summary Agent**, custom resolved-task metrics, Data Studio dashboards. |
| **2. Optimize** | Execute targeted, evaluation-verified improvements across models, prompts, caching, RAG, and agent loops. | Gemini tier routing, strict schemas/thinking tuning, explicit context caching, Ranking API/autoscaling, Batch offloading. |
| **3. Operate** | Embed continuous cost-consciousness into engineering culture through lightweight recurring reviews. | Consumer quota overrides, Budgets + Pub/Sub alerts, Spend Caps, renewal-date GSU audits. |

### Three Key Takeaways to Carry Forward
1. **Cost is a design choice:** Every engineering decision—prompt size, thinking budget, model routing, caching boundaries, always-on indexes, and loop caps—directly moves unit economics.
2. **Govern before you grow:** Quotas, per-workload budgets, and spend caps are not administrative friction; they are the safety rails enabling teams to ship agents to production confidently.
3. **The continuous loop:** Cost governance is never a single pre-launch TCO spreadsheet—running lightweight **Inform–Optimize–Operate** reviews preserves margins as traffic and models evolve.

---

## 4. Bridging FinOps Practice to `agents-cli` & Applying From Scratch

Every phase of **Inform–Optimize–Operate** maps onto an operational `agents-cli` workflow:
- **Inform (`google-agents-cli-observability`):** Emit OpenTelemetry spans and BigQuery inference sink metrics paired with application outcome logs (`resolved_tickets`) so unit KPIs stay trackable per deployment revision.
- **Optimize (`google-agents-cli-eval`):** Follow `hillclimb.md` (*Cost or latency goal*) whenever lowering thinking depth, switching model tiers, or pruning tools—protecting `cost per resolved ticket` against silent quality/escalation regressions via `train` and `holdout` gates.
- **Operate (`google-agents-cli-deploy`):** Set per-request headers (`X-Vertex-AI-LLM-Request-Type`), project quotas, Terraform billing budgets, and scheduled GSU renewal audits cleanly per environment.

### Applying These Principles From Scratch in Any New Project
1. **Define a Business-Value Unit KPI in SDD Specs Before Launch:** Pair infrastructure metrics with a clear denominator (`cost per resolved ticket`, `cost per completed workflow`) in your initial acceptance specs (`Given / When / Then`) so quality regressions that raise total resolution cost cannot hide behind token cuts.
2. **Tag Traffic Class Headers Intentionally (`"dedicated"` vs. `"shared"` vs. Default):** Document per client/endpoint whether traffic uses default PayGo spillover or enforces `"dedicated"` / `"shared"` routing headers when Provisioned Throughput is introduced.
3. **Schedule Calendar-Driven Renewal & Lightweight FinOps Reviews:** Put PT renewal resize checks (ahead of non-cancellable term rollovers) and weekly unit-KPI reviews on the team calendar from milestone one.
4. **Verify Unit-KPI & PT Overflow Logic Offline With `unittest`:** Write deterministic offline `unittest` suites testing `cost per resolved ticket` (including human-escalation penalties), PT vs. spillover routing decisions, and graceful `429` handling on `"dedicated"` requests before live deployment.
