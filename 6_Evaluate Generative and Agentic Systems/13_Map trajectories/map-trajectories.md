# Map Trajectories

## Purpose of This Document

Checking only an agent's final response tells you *what* the agent said, not *how* it got there. An agent can stumble into a valid final answer after passing bad tool arguments, hitting errors, and retrying—or it can get stuck repeating the same tool call in a loop. In production, those hidden internal faults drive up latency, waste tokens, and break unpredictably whenever prompts or tool schemas shift.

This guide explains **why** evaluating full agent **trajectories** is essential, how the **ReAct** loop structures each step, how to score trajectory alignment and internal health without brittle all-or-nothing checks, and how those principles are implemented and tested offline in this lesson.

## What This Document Covers

1. **The ReAct Loop & Trajectory Anatomy:** How `Thought -> Action -> Observation -> Final answer` turns reasoning into an inspectable log, illustrated by the 7-step sales query trace.
2. **Why Final-Answer-Only Evaluation Misleads:** Detecting **fragile recovery** before latency, cost, and brittleness reach production.
3. **Three Trajectory Evaluation Signals:** Golden alignment metrics, general trajectory characteristics, and failure root-cause categorization for hill climbing.
4. **Architecture & End-to-End Walkthrough:** Connecting the concepts to [`specs/trajectory-evaluation.md`](specs/trajectory-evaluation.md), [`trajectory_evaluator.py`](trajectory_evaluator.py), [`trajectory_eval_demo.py`](trajectory_eval_demo.py), and [`tests/test_trajectory_evaluator.py`](tests/test_trajectory_evaluator.py).
5. **Local Verification:** Running the offline `unittest` suite and demo script.
6. **Applying These Principles From Scratch in Any New Project:** Concrete steps to adopt trajectory mapping and evaluation in any new agent codebase or `agents-cli` workflow.

---

## 1. The ReAct Loop & Trajectory Anatomy

A **trajectory** is the chronological log of internal steps an agent takes to answer a request. Recording every intermediate step makes agent reasoning inspectable, steerable, and debuggable beyond the final text reply.

### The ReAct Reasoning Cycle

1. **Question:** The user submits a prompt.
2. **Thought:** The model plans the next reasoning step.
3. **Action:** The model invokes a tool, API, or subagent.
4. **Observation (from external system):** The environment returns data or an error back to the model.
5. **Cycle or resolve:** The agent repeats `Thought -> Action -> Observation` until enough evidence exists, then emits a **Final answer**.

*(Serving platforms may interrupt thinking-token generation mid-stream to inject fresh context, but the logical plan -> act -> adapt flow remains unchanged.)*

### Example: 7-Step Sales Trajectory

Consider answering `"What were yesterday's sales of item A17?"`:

1. **Thought:** Determine yesterday's date, then query sales history.
2. **Action:** `calculate_date_offset(days=1)`
3. **Observation:** `"2026-01-26"`
4. **Thought:** Query sales for `A17` on `"2026-01-26"`.
5. **Action:** `historical_sales({"item_id": "A17", "date": "2026-01-26"})`
6. **Observation:** `4882`
7. **Final answer:** `"Yesterday, January 26, 2026, sales of item A17 were 4882 units."`

Capturing all 7 steps as `ReActStep` records inside an `AgentTrajectory` lets evaluators inspect both the outcome (`"4882"`) and the path (`calculate_date_offset` followed by `historical_sales`).

---

## 2. Why Final-Answer-Only Evaluation Misleads

If an evaluator checks only whether `final_answer` contains `"4882"`, a broken trajectory can look identical to a clean one:

- **Clean path:** Calls `calculate_date_offset(days=1)`, then `historical_sales(item_id="A17", date="2026-01-26")`, and answers `"4882 units"`.
- **Fragile recovery:** First calls `calculate_date_offset(days=-1)`, hits `Error: negative days unsupported`, retries with `days=1`, calls `historical_sales(...)`, and still returns `"4882 units"`.

Final-answer checks pass both runs equally, masking **fragile recovery**: inflated latency, higher token and tool cost, and high sensitivity to minor prompt or tool updates. In [`trajectory_evaluator.py`](trajectory_evaluator.py), `evaluate_trajectory()` explicitly sets `fragile_recovery = True` whenever `final_answer_correct` is `True` alongside either an internal error (`error_steps > 0`) or extra actions beyond the golden sequence (`len(actual_sig) > len(golden_sig)`).

---

## 3. Three Trajectory Evaluation Signals

Evaluating trajectories reliably requires combining three complementary signals rather than relying on a single binary pass/fail check:

| Signal Category | What It Measures | Key Metrics in This Lesson | Why It Matters |
| :--- | :--- | :--- | :--- |
| **1. Golden trajectory alignment** | How closely actual actions and arguments match a reference path | `exact_action_match`, `in_order_golden_coverage`, `tool_precision`, `tool_recall` | Distinguishes missing or wrong-argument calls from harmless extra lookups that still execute golden steps in order. |
| **2. General trajectory characteristics** | Operational health, overhead, and stuck behavior | `total_steps`, `action_count`, `internal_error_rate`, `step_efficiency`, `loop_stagnation_detected`, `fragile_recovery` | Exposes bloated paths, repeated identical tool calls (loops), and silent error retries that inflate cost and latency. |
| **3. Failure categorization** | Root-cause buckets across failed or degraded traces | `failure_categories` (`tool_misuse`, `argument_mismatch`, `loop_stagnation`, `reasoning_error`) | Aggregates counts via `prioritize_hill_climb_fixes()` so teams fix the most frequent breakage class first. |

### Exact Sequence Match vs. Subsequence & Precision/Recall

- **`exact_action_match`** requires the exact sequence of `(tool_name, sorted_args)` calls with zero extra or missing steps.
- **`in_order_golden_coverage`** scans the actual action list for the golden sequence in relative order. If an agent inserts a harmless extra lookup (such as `check_catalog_status`) between two valid golden calls, `exact_action_match` is `False`, while `in_order_golden_coverage` remains `1.0`, `tool_recall` remains `1.0`, and `tool_precision` drops below `1.0`.
- **`loop_stagnation_detected`** triggers whenever two or more consecutive actions share the exact same `(tool_name, sorted_args)` signature, paired with `step_efficiency < 1.0`.

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Log["Agent Trajectory Log\nThought -> Action -> Observation -> Final Answer"] --> Eval
    Golden[("Golden Trajectory\nExpected Tool Calls & Args")] --> C1

    subgraph Eval["Trajectory Evaluation Engine"]
        C1["1. Golden Alignment\nExact / In-Order / Tool P & R"]
        C2["2. General Characteristics\nStep Count / Error Rate / Loops"]
        C3["3. Failure Categorization\nTool Misuse / Argument / Loop / Reasoning"]
    end
    C1 & C2 --> Fragile{"Final OK + Internal Faults?"}
    Fragile -->|"Yes"| Flag["Flag Fragile Recovery\nCost & Latency Risk"]
    C3 --> Prio["Ranked Hill-Climb Priorities"]
```

Walk through the lesson files from specification to tests:

1. **Specification ([`specs/trajectory-evaluation.md`](specs/trajectory-evaluation.md)):** Captures the rationale, visual architecture, pinned Python runtime and evaluation rules, component contracts and invariants, and five Gherkin acceptance scenarios.
2. **Core Evaluator ([`trajectory_evaluator.py`](trajectory_evaluator.py)):**
   - `ReActStep`, `AgentTrajectory`, and `GoldenTrajectory` model traces and reference tool-call sequences as immutable frozen dataclasses.
   - `_canonical_action()` and `_canonical_expected()` normalize `(tool_name, sorted_args)` tuples so dict key order never skews comparisons.
   - `evaluate_trajectory()` computes golden alignment (`exact_action_match`, `in_order_golden_coverage`, `tool_precision`, `tool_recall`), operational health (`internal_error_rate`, `step_efficiency`, `loop_stagnation_detected`, `fragile_recovery`), and `failure_categories`.
   - `prioritize_hill_climb_fixes()` tallies `failure_categories` across a batch of trajectories and returns root causes sorted descending by count.
3. **Runnable Demo ([`trajectory_eval_demo.py`](trajectory_eval_demo.py)):**
   - `build_sales_golden()` defines the 2-action reference for yesterday's `A17` sales (`calculate_date_offset(days=1)` then `historical_sales(item_id="A17", date="2026-01-26")`, expecting `"4882"`).
   - `run_demo()` evaluates three traces—a clean 7-step trajectory, a fragile-recovery trace (`days=-1` error followed by retry), and a 3-call stagnant loop—and prints the comparison summary plus ranked hill-climb priorities.
4. **Offline Unit Tests ([`tests/test_trajectory_evaluator.py`](tests/test_trajectory_evaluator.py)):** `TrajectoryEvaluatorTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run the offline unit test suite and demo script from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python trajectory_eval_demo.py
```

Observed verification behavior:
- `python -m unittest discover -s tests -v` runs all 6 tests in `TrajectoryEvaluatorTests` and exits with `OK`.
- `python trajectory_eval_demo.py` prints JSON showing:
  - `clean_exact_match: true` and `clean_fragile_recovery: false` for the 7-step golden trace
  - `fragile_final_answer_ok: true`, `fragile_internal_error_rate: 0.125`, and `fragile_recovery_flagged: true` for the retry-after-error trace
  - `loop_stagnation_flagged: true` for the repeated `calculate_date_offset` trace
  - `hill_climb_priorities` ranking `tool_misuse`, `argument_mismatch`, and `loop_stagnation` across the batch

---

## 6. Applying These Principles From Scratch in Any New Project

To establish trajectory mapping and evaluation in any new agentic project:

1. **Log Structured `Thought -> Action -> Observation -> Final Answer` Traces:** Record every tool name, normalized arguments, observation status (`had_error`), and final answer rather than saving only the final user-facing string.
2. **Pair Outcome Checks with Alignment & Health Signals:** Never rely on `final_answer_correct` alone. Track `in_order_golden_coverage`, `tool_precision`, `tool_recall`, `internal_error_rate`, `step_efficiency`, and `fragile_recovery` so silent retries and bloated paths are caught before release.
3. **Detect Loops Deterministically:** Add an automated check for repeated consecutive `(tool_name, args)` invocations (`loop_stagnation_detected`) in offline tests and CI trace checks.
4. **Use Rubric-Based Trajectory Grading in Live `agents-cli` Evals:** When evaluating ADK agents with `agents-cli eval run`, pair deterministic code checks with `multi_turn_task_success`, `multi_turn_trajectory_quality`, and `multi_turn_tool_use_quality` (which tolerate valid step reorderings better than rigid fixed call lists), and run `agents-cli eval analyze` to cluster failures.
5. **Rank Root Causes Before Iterating:** Aggregate failure categories (`tool_misuse`, `argument_mismatch`, `loop_stagnation`, `reasoning_error`) across failing traces so each hill-climbing iteration targets the highest-frequency bottleneck first.
