# Read and Triage Evaluation Results in the Console

## Purpose of This Document

An offline bulk evaluation can generate hundreds of scores across dozens of multi-turn conversations. Reading cases one by one without a structured triage path wastes time on noise and obscures whether a bad outcome came from the agent's reasoning, a misconfigured metric, or broken telemetry. This guide explains **why** console evaluation reports separate **summary metrics**, **per-case rubric verdicts**, and **underlying execution traces**, shows how to branch cleanly between **triaging a failing score** and **debugging empty scores**, and compares **Console triage** against **BigQuery SQL evaluation**.

## What This Document Covers

1. **Top-Down Console Triage Funnel:** Moving efficiently from run-wide summary metrics to failing per-case conversations.
2. **Reading Verdicts by Metric Type:** Contrasting **Adaptive Rubric Metrics** (`Pass`/`Fail` rubrics + judge rationale) against **Static Rubric Metrics** (`0`-to-`1` scores + explanation).
3. **Trace Backtracking vs. Empty-Score Telemetry Diagnostics:** Tracing a failing score to its root turn versus verifying Cloud Trace span attributes (`gen_ai.agent.name`, `gen_ai.conversation.id`), Cloud Storage output paths, and auth when scores come back empty.
4. **Evaluating Captured Events with BigQuery SQL:** Measuring operational cost/latency, computing `EXACT` / `IN_ORDER` / `ANY_ORDER` tool trajectories, and running `AI.SCORE` judge queries—plus when to pick the Console vs. SQL.
5. **Alignment with `agents-cli eval`:** How the same summary/per-case/rationale structure appears in local CLI evaluation artifacts.
6. **Applying These Principles From Scratch in Any New Project:** Practical steps to ship debuggable evaluations, telemetry invariants, and triage workflows in any agent repository.

---

## 1. Top-Down Console Triage Funnel

A completed evaluation report is layered deliberately so you narrow hundreds of rows down to a handful of actionable conversations before reading full transcripts:

1. **Summary metrics (Run-wide view):** Aggregate scores across every evaluated case surface the agent's weakest capability first (for example, low `Agent Multi-Turn Task Success` despite high `Safety`), showing *where* to focus before opening any single case.
2. **Per-case results (Case list):** Lists the individual conversations behind those aggregate numbers so you sort/filter directly to failing rows rather than sampling blindly.
3. **Verdict & Trace view (Root-cause layer):** Lets you inspect *why* the judge failed a case and jump straight into the underlying conversation trace to isolate the exact offending turn.

```mermaid
flowchart TB
    Report["Completed Evaluation Report\n(Summary Metrics -> Per-Case Results)"] --> Check{"Did Cases Return Scores?"}
    Check -->|"No (Empty Results)"| PreCheck["Confirm Cloud Storage Output Path\n& Environment Auth"]
    PreCheck --> TraceAttr["Open Same Run in Cloud Trace\nInspect Agent Span"]
    TraceAttr --> FixSpan["Verify Required Attributes:\ngen_ai.agent.name & gen_ai.conversation.id"]

    Check -->|"Yes (Failing Case Row)"| Verdict["Open Failing Case Verdicts\n(Adaptive Pass/Fail OR Static 0..1 + Rationale)"]
    Verdict --> OpenTrace["Drill Into Underlying Conversation Trace"]
    OpenTrace --> RootTurn["Backtrack to Root Turn\nWhere Agent Behavior Diverged"]
```

---

## 2. Reading Verdicts by Metric Type

A low score only flags *that* something failed; per-case results explain *why*. How a verdict renders depends on whether the metric adapts to each conversation or enforces one fixed standard:

| Metric Type | Example Metrics | Output Structure | What to Inspect When Triaging |
| :--- | :--- | :--- | :--- |
| **Adaptive Rubric Metric** | `Agent Multi-Turn Task Success` | Generates a unique set of `Pass` / `Fail` rubrics per case and reports the passing rate over those rubrics. | Read each failed rubric's natural-language **rationale** to see the exact expectation from that prompt the judge decided the agent missed. |
| **Static Rubric Metric** | `Agent Hallucination`, `Safety` | Applies one shared scoring definition identically across every case, returning a `0`-to-`1` numeric score. | Read the accompanying **explanation** to verify whether an ungrounded claim or policy violation occurred. |

---

## 3. Root-Turn Backtracking vs. Empty-Score Diagnostics

Once per-case verdicts tell you *which criterion* failed, opening the **trace** reveals *when and why* it failed:

### Path A: Triaging a Failing Score (Deepest Triage Level)
1. **Report** flags which aggregate metric is weak.
2. **Per-case results** pinpoint the failing conversation and rubric rationale.
3. **Trace view** exposes every ordered turn, tool argument, and tool response so you can **backtrack** past downstream symptoms to the earliest root turn where the agent took a wrong branch (such as skipping clarification or calling a tool with invalid parameters).

### Path B: Troubleshooting Empty Results
When an evaluation run completes with **no scores at all**, the root cause is almost always **missing telemetry rather than a broken evaluation engine**:
1. Before re-running, confirm your **Cloud Storage (`gs://`) output path** is configured and your **environment is authenticated**.
2. Open the run's trace in **Cloud Trace** and inspect the top-level **agent span**.
3. Verify required OpenTelemetry attributes are populated—specifically **`gen_ai.agent.name`** (which must match your agent's configured name) and **`gen_ai.conversation.id`**. Missing either attribute causes span queries to return empty results rather than explicit errors.

---

## 4. Evaluate with SQL, Too (BigQuery Analytics)

The Console evaluation UI is only one consumer of recorded traces. When the same spans and events stream into BigQuery (such as via `BigQueryAgentAnalyticsPlugin`), three complementary evaluations become standard SQL queries:

1. **Operational metrics (Latency, Tokens & Turns):**
   Aggregate turn efficiency, latency, and token usage grouped by agent:
   ```sql
   SELECT agent, AVG(usage_total_tokens), AVG(total_ms)
   FROM agent_analytics.v_llm_response
   GROUP BY agent;
   ```
2. **Deterministic trajectory matching (`EXACT`, `IN_ORDER`, `ANY_ORDER`):**
   Aggregate `tool_name ORDER BY timestamp` per session (or per `invocation_id` for single-turn tool checks) and compare against an expected golden tool list:
   - **`EXACT`:** Identical sequence with no extra or missing tool calls.
   - **`IN_ORDER`:** All golden tools appear in order (extra helper calls allowed).
   - **`ANY_ORDER`:** Every required golden tool ran regardless of ordering.
3. **LLM-as-a-judge inside SQL (`AI.SCORE`):**
   Reconstruct each conversation transcript from the log and score policy adherence inline, sorting ascending to surface the worst sessions first:
   ```sql
   AI.SCORE(('Rate 1–10 how well the agent followed the policy: ', conversation))
   ```

### Choosing Between the Console and BigQuery SQL

| Use Case | Best Tool | Why |
| :--- | :--- | :--- |
| Predefined platform rubrics & automated failure clustering | **Gemini Evaluation Console** | Built-in adaptive/static rubric grading, rationale viewer, and turn trace drill-down. |
| Correlating quality with cost, tenants, or business KPIs | **BigQuery SQL** | Directly joins `AI.SCORE` quality or tool trajectories against token spend, latency, customer tier, or conversion outcomes. |

---

## 5. Alignment with Local `agents-cli eval` Workflows

The same triage hierarchy applies when running local evaluations via `agents-cli eval run`:
- Output JSON artifacts written to `artifacts/grade_results/results_<timestamp>.json` expose **`summary_metrics[]`** (`mean_score`, `num_cases_error`) at the top level and **`eval_case_results[k]`** (mapped back via `eval_case_index` to `eval_case_id`) with per-metric **`score`**, **`explanation`**, and **`error_message`**.
- Just like console triage, always inspect per-case explanations and check `num_cases_error` / stderr warnings for dropped cases rather than trusting a passing mean alone, and never relax metric thresholds to make a failing case pass.

---

## 6. Applying These Principles From Scratch in Any New Project

To make evaluation failures fast to diagnose and impossible to hide in any brand-new agent project:

1. **Enforce Required OTel Span Attributes Early:** Validate in staging tests that every root agent span exports `gen_ai.agent.name` (matching `root_agent` name) and `gen_ai.conversation.id`—before running expensive LLM judges—so empty evals never waste debug cycles.
2. **Adopt Top-Down Triage by Default:** Configure dashboards and `agents-cli eval` reports to pair aggregate means with case-level `explanation` / rationale fields and direct trace links (`Summary -> Per-Case Rationale -> Root Turn Trace`).
3. **Combine Adaptive Rubrics with Static Safety & Hallucination Checks:** Use adaptive per-case rubrics (`multi_turn_task_success`) to explain nuanced multi-turn goals alongside fixed `safety` and `hallucination` gates.
4. **Export Traces to BigQuery When Quality Meets Business Metrics:** Route runtime events to analytics views so SQL queries can track `AVG(usage_total_tokens)`, `AVG(total_ms)`, deterministic tool trajectories (`EXACT` / `IN_ORDER` / `ANY_ORDER`), and `AI.SCORE` audits joined against cost or tenant attributes.
5. **Turn Triaged Production Failures Into Regression Cases:** Whenever backtracking exposes a root-turn failure, capture that conversation as a regression case in your Spec-Driven dataset and verify every fix passes both `unittest` / schema invariants and `agents-cli eval run` before redeploying.
