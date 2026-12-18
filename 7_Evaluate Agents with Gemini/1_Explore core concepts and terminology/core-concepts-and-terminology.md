# Explore Core Concepts and Terminology: Gemini Agent Evaluation

## Purpose of This Document

This guide introduces the **core concepts, vocabulary, and Quality Flywheel loop** for evaluating AI agents on the Gemini platform. It explains why grading autonomous, tool-using agents requires inspecting full execution trajectories rather than just final text replies, and walks through an offline Python simulation of a day-zero **Google Cloud Support triage agent** moving through its first evaluation and optimization lap.

## What This Document Covers

- **Agent Evaluation vs. Traditional Model Evaluation:** Why single-response (`one prompt -> one answer`) checks miss silent tool and multi-turn failures.
- **Gemini Agent Evaluation Glossary:** The core runtime units, evaluation primitives, and workflow/monitoring concepts—plus why `Metric` definitions must come before any evaluation run.
- **The Quality Flywheel Lap:** How teams turn recorded traces into compounding quality gains via *Evaluate -> Analyze IssueClusters -> Optimize -> Re-evaluate*.
- **Architecture & End-to-End Walkthrough:** Mapping every concept directly to the lesson's SDD specification, Python implementation, Cloud Support demo, and 1-to-1 Gherkin unit tests.
- **Local Verification & From-Scratch Adoption:** Exact commands to run everything offline and a practical checklist for adopting agent evaluation in any new project.

---

## Why Agent Evaluation Differs From Traditional Model Evaluation

Traditional model evaluation treats an LLM like a stateless text generator: send one prompt, receive one answer, and compare that final string against a reference answer.

Tool-using agents break that assumption because **the path to the answer matters as much as the text of the answer**:

- **Multi-step behavior:** An agent interprets intent across turns, selects tools, passes structured parameters, and maintains goal alignment from start to finish.
- **Fluent text can hide broken actions:** Consider a day-zero **Google Cloud Support triage agent** handling a P1 production outage. If the agent replies *"Your ticket is escalated with high priority to on-call engineering"* while secretly calling `close_ticket(priority="low")` instead of `escalate_ticket(priority="high")`, traditional final-text evaluation marks the run as a **100% pass**.
- **Grading immutable behavior:** Gemini agent evaluation inspects recorded execution traces—every user input, ordered tool call, parameter dictionary, and turn response—rather than trusting the last string alone.

> **Course Running Example:** Throughout this module, you start with a **day-zero Google Cloud Support triage agent** that has zero eval cases, zero test data, and zero production traces, and systematically build an evaluation-driven improvement loop around it.

---

## Gemini Agent Evaluation Glossary

Understanding Gemini's evaluation tooling becomes straightforward once you group its terms into three layers:

### 1. Runtime Units (What the Agent Produces)

| Term | Meaning | Why It Matters |
|---|---|---|
| **Deployed agent** | An ADK agent hosted on the Gemini platform agent runtime. | The system under test whose instructions and tool policies you iterate on. |
| **Trace** | An **immutable** record of one agent invocation (a single turn), capturing inputs, tool calls, and responses in order. | Immutability ensures grading reflects exact runtime behavior rather than mutable post-hoc state. |
| **Session** | A multi-turn user–agent conversation grouping multiple ordered traces. | Lets evaluators detect multi-turn goal drift or cross-turn tool dependencies. |

### 2. Evaluation Primitives (How You Measure Quality)

| Term | Meaning | Why It Matters |
|---|---|---|
| **Eval case** | A test case pairing starting prompt(s), a reference answer, and expected tool calls. | Encodes concrete expectations for both final output and tool trajectory. |
| **Metric** | A rule scoring one single-turn or multi-turn behavior. | **Prerequisite rule:** metrics *must* be defined before any experiment, online monitor, or analysis can run. |
| **Evaluation suite** | The toolset measuring agent performance across eval cases using registered metrics. | Enforces that metrics exist first and aggregates per-case verdicts into reports. |

### 3. Workflow & Monitoring (How Quality Improves Over Time)

| Term | Meaning | Why It Matters |
|---|---|---|
| **Experiment** | An offline evaluation run and its report on the **Experiments** tab in the console. | Gives you a repeatable baseline and post-change comparison before shipping changes. |
| **Online monitor** | A scheduled job scoring a sample of live production traffic. | Catches unexpected behavior and quality drift in production before users report it. |
| **Issue cluster** | Failures grouped by recurring root cause (`wrong_tool`, `bad_parameter`, `goal_drift`). | Enables batch fixing of systemic prompt or tool flaws instead of one-off triage. |
| **Quality Flywheel** | The iterative *Evaluate -> Analyze -> Optimize* hill-climbing cycle. | Turns every batch of traces into measurable, regression-free improvement. |

---

## The Quality Flywheel Lap (Evaluate -> Analyze -> Optimize)

Rather than guessing which prompt tweak might help, the **Quality Flywheel** runs an intentional **hill-climbing** loop:

1. **Evaluate the agent**
   - Open the agent workspace in the Google Cloud console (or invoke the evaluation suite locally).
   - Ensure your `Metric` definitions are registered first, then run evaluation suites to capture baseline performance (`Experiment` offline or `Online monitor` on sampled live traffic).
2. **Analyze results for issue clusters**
   - Inspect per-case metric verdicts and the underlying `Session` traces—not just the top-line average, because a high mean pass rate can still hide critical single-case failures.
   - Group failures into **issue clusters** to spot recurring tool-selection mistakes, bad parameters, or conversation drift.
3. **Optimize instructions & tools**
   - Update system instructions, prompt parameters, and tool policies/definitions using the SDK or ADK.
   - **Re-evaluate** against the same suite to close the lap—confirming net positive quality lift (`quality_delta > 0`) and verifying zero regressions before starting the next lap.

In live ADK projects managed with `google-agents-cli`, this same loop maps directly to running `agents-cli eval run` (inspecting per-case rationales in `artifacts/grade_results/`), clustering failures with `agents-cli eval analyze`, fixing instructions or tool descriptions, and optionally tuning prompts with `agents-cli eval optimize`.

---

## Architecture & End-to-End Walkthrough

```mermaid
flowchart LR
    Agent["Deployed ADK Agent\n(Cloud Support Triage)"] --> Session["Session\n(Multi-turn Conversation)"]
    Session --> Trace["Trace 1..N\n(Immutable Inputs, Tool Calls, Output)"]
    Cases["EvalCase Set\n(Prompts + Expected Tools + Ref Answer)"] --> Suite["EvaluationSuite"]
    Metrics["Metrics\n(Prerequisite Defined First)"] --> Suite
    Trace --> Suite
    Suite --> Exp["Experiment\n(Offline Tab Report)"]
    Suite --> Mon["OnlineMonitor\n(Scheduled Traffic Sample)"]
    Exp --> Clusters["IssueCluster Analyzer\n(Group Recurring Root Causes)"]
    Mon --> Clusters
    Clusters --> Opt["Optimize ADK Instructions & Tools"]
    Opt -->|Next Quality Flywheel Lap| Agent
```

### Lesson Artifacts

| Artifact | Purpose |
|---|---|
| [`specs/agent_eval_foundation.md`](specs/agent_eval_foundation.md) | 5-section SDD specification: Background ("Why"), Visual Architecture, Pinned Versions, Technical Design contracts, and 5 Gherkin acceptance scenarios. |
| [`agent_eval_foundation.py`](agent_eval_foundation.py) | Offline standard-library models for `ToolCall`, `Trace`, `Session`, `DeployedAgent`, `EvalCase`, `Metric`, `EvaluationSuite`, `IssueCluster`, and `QualityFlywheel`. |
| [`cloud_support_flywheel_demo.py`](cloud_support_flywheel_demo.py) | Executable walkthrough contrasting traditional text-only scoring against multi-metric agent evaluation, running one Quality Flywheel lap, and checking an online monitor sample. |
| [`tests/test_agent_eval_foundation.py`](tests/test_agent_eval_foundation.py) | `unittest` suite mapping 1-to-1 to all 5 Gherkin scenarios plus the end-to-end demo. |

### How the Code Brings Each Concept to Life

1. **Immutable capture (`Trace` and `Session` in [`agent_eval_foundation.py`](agent_eval_foundation.py)):**
   - `ToolCall` and `Trace` are `@dataclass(frozen=True)` objects; `ToolCall.from_dict()` sorts parameters into an immutable tuple so post-run tampering raises `FrozenInstanceError`.
   - `Session.add_trace()` appends 1-based turns and exposes `Session.traces` as an immutable tuple snapshot.
2. **Traditional vs. Agent Metrics:**
   - `traditional_final_text_metric()` checks only whether `reference_answer` appears in the last trace's `model_response`.
   - `tool_selection_and_params_metric()` flattens every `ToolCall` across all session traces and distinguishes wrong tool names (`wrong_tool:...`) from parameter mismatches (`bad_parameter`).
   - `conversation_flow_metric()` verifies `goal_aligned` across every turn (`root_cause="goal_drift"` when false).
3. **Prerequisite Metric Gate & Clustering (`EvaluationSuite`):**
   - Calling `run_experiment()` or `run_online_monitor()` without at least one registered `Metric` raises `RuntimeError` via `_require_metrics()`.
   - `_score_batch()` aggregates failing verdicts by `root_cause` into sorted `IssueCluster` records.
4. **Cloud Support Flywheel Demo ([`cloud_support_flywheel_demo.py`](cloud_support_flywheel_demo.py)):**
   - Evaluates a day-zero agent (`instruction="Be polite and concise."`) across three cases (`outage_p1`, `quota_check`, `general_docs`).
   - **Traditional eval** scores `1.0` because the replies sound polite—even though `outage_p1` called `close_ticket` and `quota_check` passed `region="wrong-region"`.
   - **Agent eval baseline** exposes the true `0.3333` pass rate with two clusters (`bad_parameter` and `wrong_tool:['close_ticket']!=expected:['escalate_ticket']`).
   - **Optimize & Re-evaluate** appends `strict_escalation` (with `escalate_ticket` policy `{"priority": "high"}`) and `check_quota_first`, lifting `post_optimization_pass_rate` to `1.0` (`quality_delta: 0.6667`, `remaining_clusters: []`).
   - **Online monitor** scores a live sample containing one drifted session, reporting `pass_rate: 0.5`, `drift_detected: true`, and cluster `["goal_drift"]`.

---

## Local Verification

Run the offline unit test suite and demo directly from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python cloud_support_flywheel_demo.py
```

- `unittest` runs **6 tests** (the 5 Gherkin scenario checks in [`tests/test_agent_eval_foundation.py`](tests/test_agent_eval_foundation.py) plus `test_demo_runs_cleanly`) completely offline with zero network calls or API keys.
- `cloud_support_flywheel_demo.py` prints a JSON summary showing `traditional_pass_rate` (`1.0`), `flywheel_lap_1` (`0.3333` -> `1.0`, `quality_delta: 0.6667`), and `online_monitor` (`drift_detected: true`).

---

## Applying These Principles From Scratch in Any New Project

1. **Instrument immutable traces before writing evals:** Ensure every agent turn records `(turn_index, user_input, tool_calls, model_response)` in an append-only session structure so grading reflects actual tool execution rather than just the final string.
2. **Define metrics before running experiments or monitors:** Establish explicit single-turn and multi-turn metrics (tool selection, parameter accuracy, conversation flow/goal alignment, policy checks) and enforce a hard check rejecting runs with zero metrics.
3. **Seed a minimal day-zero `EvalCase` set:** Start with 2–5 core user intents covering expected tool calls and reference expectations—you do not need hundreds of cases to start lap 1.
4. **Cluster failures instead of patching anecdotes:** Run an offline baseline `Experiment`, group failures by `root_cause` into `IssueCluster` buckets, and inspect the underlying traces.
5. **Close the Quality Flywheel lap on every edit:** Update ADK instructions or tool schemas/policies, re-run the exact same suite, and verify a positive `quality_delta` with zero regressions across previously passing cases.
6. **Add scheduled online monitoring:** Sample live production sessions against your established metrics with a minimum pass-rate threshold so `goal_drift` or tool regressions trigger alerts before customers escalate them.
