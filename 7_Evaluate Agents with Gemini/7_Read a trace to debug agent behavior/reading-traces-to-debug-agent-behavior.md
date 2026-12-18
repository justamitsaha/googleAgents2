# Reading Traces to Debug Agent Behavior

## Purpose of This Document

Evaluation metrics tell you **whether** an agent failed, not **why** it failed—or whether the evaluator itself made a mistake. This guide explains how to use execution traces as authoritative ground truth, audit LLM-judge scores against real tool telemetry, and walk backward from a failing final answer to isolate and fix the earliest root-cause turn.

## What This Document Covers

- **Traces as Ground Truth vs. Judge Summaries:** Why ordered tool calls, arguments, and turn-by-turn replay settle disputes between agent defects and noisy judges.
- **Symptom vs. Root Cause in Multi-Turn Sessions:** How one unconfirmed assumption in Turn 1 cascades through downstream tool calls into a fluent-but-wrong answer in Turn 3.
- **Backward Root-Turn Debugging:** The three-step workflow to trace upstream from symptom to root turn and write an instruction-level fix.
- **Architecture & End-to-End Walkthrough:** How the lesson specification, Python trace inspector, offline demo, and unit tests implement these concepts.
- **Local Verification & New-Project Checklist:** Exact offline commands to verify the implementation and concrete steps to apply trace debugging in any new project.

---

## 1. Traces as Ground Truth & Auditing the Judge

### Why Scores Alone Mislead Debugging

An automated metric score (for example, `0.20`) and its natural-language rationale are **secondary summaries**. Relying on a judge rationale without reading the underlying trace creates two costly failure modes:

1. **Chasing a phantom bug (False Negative):** A noisy LLM judge penalizes an agent that actually asked the right clarifying question and called the right tools. If you rewrite your agent's prompt to appease a noisy judge, you risk breaking healthy behavior.
2. **Ignoring a silent failure (False Positive):** A generous judge gives a high score to a fluent, polite response that checked the wrong backend resource.

### What Makes a Trace Authoritative

A trace—inspected in the console's **`Traces` tab**, multi-turn **`Session view`**, or local OpenTelemetry telemetry—captures **what the agent actually did**, not what a rubric hoped it did:

- **Exact model inputs:** The user prompt and conversation context available at each turn.
- **Ordered tool calls and arguments:** Which tools fired, in what sequence, and with which exact parameter values.
- **Emitted responses:** The exact text returned to the user at each turn.

When you replay a session turn by turn and compare it against the actual target entity (for example, `cloud_sql`) and the judge's pass threshold (`pass_threshold = 0.75` in this lesson's offline auditor), every evaluation outcome falls into one of four clear buckets:

| Trace Ground Truth | Judge Score (`>= 0.75`) | Audit Classification | Debugging Action |
|---|---|---|---|
| Healthy (no wrong-entity turns) | Pass | `CONFIRMED_PASS` | Ship or expand regression coverage |
| Healthy (no wrong-entity turns) | Fail | `NOISY_JUDGE_FALSE_NEGATIVE` | Keep the agent; calibrate or replace the judge/rubric |
| Unhealthy (wrong-entity turn found) | Pass | `NOISY_JUDGE_FALSE_POSITIVE` | Fix the agent's root turn and tighten assertions |
| Unhealthy (wrong-entity turn found) | Fail | `REAL_BEHAVIOR_FAILURE` | Backtrack to the root turn and fix the agent |

---

## 2. Symptom vs. Cause & Backward Root-Turn Debugging

### Why Fixing the Final Turn Fails

In multi-turn conversations, errors compound. A model that guesses wrong on Turn 1 does not magically recover on Turn 3—instead, it builds coherent reasoning on top of bad evidence. Editing the prompt to say *"do not tell users to restart a healthy VM"* only suppresses the surface symptom while leaving the underlying tool-selection flaw intact.

### Canonical Wrong-Product Failure (`"my instance is down"`)

Consider a user who runs **Cloud SQL** and sends the ambiguous message `"my instance is down"`:

1. **Turn 1 (Root Cause):** The agent guesses without asking and calls `lookup_resource(type="compute")`. Everything downstream is now locked onto Compute Engine.
2. **Turn 2 (Propagation):** Following its own Turn 1 context, the agent calls `get_logs(service="compute")` and retrieves Compute Engine logs.
3. **Turn 3 (Symptom):** When asked `"what should I do?"`, the agent replies `"Your VM looks healthy, try restarting it."`—grammatically fluent, grounded in the logs it fetched, and completely wrong for a Cloud SQL outage.

### The 3-Step Backward Root-Turn Workflow

Instead of reading top-down and stopping at the ugly answer, debug from the failure backward:

1. **Anchor on the symptom turn:** Identify the failing final response (Turn 3) where the wrong advice or incorrect outcome became visible.
2. **Walk backward upstream:** Inspect each preceding turn in reverse chronological order—checking `assumed_entity` and every recorded tool call argument (`type`, `service`, `product`)—until you reach the **earliest** turn that forced the wrong path (Turn 1). Intermediate bad turns (Turn 2) are marked as **propagated turns**, not root causes.
3. **Translate the root turn into an actionable fix:** Identify what decision failed at that earliest turn. Here, calling `lookup_resource` before disambiguating the product requires an explicit clarification rule: *ask a clarifying question before calling `lookup_resource` when product intent is ambiguous.*

Once that rule is enabled (`ClarifyingSupportAgent(clarify_ambiguous_product=True)`), Turn 1 asks `"Which Google Cloud product is this instance running on (e.g., Compute Engine or Cloud SQL)?"` with zero premature tool calls, and Turn 2 receives `"cloud_sql"` and cleanly calls `lookup_resource(type="cloud_sql")` and `get_logs(service="cloud_sql")`.

---

## 3. Architecture & End-to-End Walkthrough

```mermaid
flowchart RL
    T3["Turn 3: Symptom - VM looks healthy, try restarting it"] -->|Walk Backward| T2["Turn 2: Propagation - get_logs service=compute"]
    T2 -->|Walk Backward| T1["Turn 1: Root Turn - lookup_resource type=compute"]
    T1 --> Fix["Actionable Fix: Ask clarifying question before calling lookup_resource"]

    Judge["Metric Score / Rationale"] --> Audit{"Audit Against Trace Ground Truth"}
    T1 --> Audit
    Audit -->|Trace Wrong + Low Score| Bug["Real Behavior Failure"]
    Audit -->|Trace Right + Low Score| Noisy["Noisy Judge False Negative"]
    Audit -->|Trace Wrong + High Score| FalsePos["Noisy Judge False Positive"]
    Audit -->|Trace Right + High Score| Pass["Confirmed Pass"]
```

### Lesson File Map

- **Specification (Single Source of Truth):** [`specs/root_turn_backtracking.md`](specs/root_turn_backtracking.md) defines the rationale, architecture diagram, pinned dependencies, component contracts, and five Gherkin acceptance scenarios.
- **Core Trace Debugger:** [`trace_debugger.py`](trace_debugger.py) implements:
  - Immutable trace structures: `RecordedToolCall`, `SessionTurn`, `SessionTraceLog` (with `replay()` for chronological turn inspection), and `BacktrackReport`.
  - `_turn_targets_wrong_entity()` and `backtrack_to_root_turn()` to walk `reversed(session_log.turns)`, separate `symptom_turn`, `propagated_turns`, and `root_turn`, and return `root_turn=None` on clean sessions without inventing faults.
  - `audit_judge_score()` to cross-check `judge_score` (default `pass_threshold=0.75`) against trace ground truth.
  - `ClarifyingSupportAgent` with `clarify_ambiguous_product` toggling between the 3-turn Compute Engine failure and the 2-turn clarification-first Cloud SQL resolution.
- **Runnable Offline Demo:** [`trace_debug_demo.py`](trace_debug_demo.py) executes `run_demo()`, printing JSON with `buggy_replay`, `buggy_backtrack`, `buggy_audit`, `fixed_root_turn`, and `noisy_judge_audit_on_fixed_trace`.
- **1-to-1 Gherkin Unit Tests:** [`tests/test_trace_debugger.py`](tests/test_trace_debugger.py) maps one test method to each of the five Gherkin scenarios plus `test_demo_runs_cleanly` to verify the full offline workflow.

---

## 4. Local Verification

Run the offline unit test suite and demo script from inside the lesson directory (`7_Read a trace to debug agent behavior`):

```powershell
python -m unittest discover -s tests -v
python trace_debug_demo.py
```

Expected verification behavior:

- `unittest` runs all 6 tests (`test_scenario_1_...` through `test_scenario_5_...` plus `test_demo_runs_cleanly`) offline in a few milliseconds and reports `OK`.
- `trace_debug_demo.py` prints structured JSON showing:
  - `buggy_backtrack`: `symptom_turn: 3`, `propagated_turns: [2]`, `root_turn: 1`, and the clarification-first `actionable_fix`.
  - `buggy_audit`: `"REAL_BEHAVIOR_FAILURE"`.
  - `fixed_root_turn`: `null` (confirming the clarification fix resolves the root turn).
  - `noisy_judge_audit_on_fixed_trace`: `"NOISY_JUDGE_FALSE_NEGATIVE"` when a noisy judge still scores the fixed session `0.20`.

---

## 5. Applying These Principles From Scratch in Any New Project

Follow this checklist whenever you debug multi-turn agent failures or low evaluation scores in a new codebase:

1. **Capture ordered turn telemetry from day one:** Record every user prompt, tool call name, tool arguments, and emitted response per turn (for example, via OpenTelemetry spans in `agents-cli` / ADK or a structured `SessionTraceLog`).
2. **Never trust an evaluation score in isolation:** Before changing prompts on a failing eval case, open the trace (`Traces` tab, `Session view`, or local trace log) and confirm whether the tool sequence and arguments actually failed (`REAL_BEHAVIOR_FAILURE`) or whether the judge misgraded a valid run (`NOISY_JUDGE_FALSE_NEGATIVE`).
3. **Debug backward, not top-down:** Start at the failing final turn (symptom), inspect each preceding turn in reverse order, and stop only at the **earliest** decision that forced the wrong trajectory (root turn).
4. **Fix the decision boundary, not the wording:** When a root turn guesses under ambiguity, add an explicit clarification gate or tighten tool descriptions/parameter preconditions before the first tool call rather than patching downstream response text.
5. **Turn every confirmed trace failure into a regression test:** Capture the failing multi-turn case in your `eval` dataset and/or offline `unittest` suite so the root-turn fix stays verified after future prompt or model changes.
