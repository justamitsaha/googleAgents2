# Run ADK Evals and Read the Criteria

## Purpose of This Document

Authoring `.test.json` and `.evalset.json` datasets only pays off once you run them at the right cadence and understand how ADK grades tool calls and answers against pass thresholds. This guide explains **the three entry points into ADK's shared evaluation engine** (`adk web`, `adk eval`, and `pytest`), breaks down **the two fast unbilled local reference metrics** (`tool_trajectory_avg_score` and `response_match_score`), shows how **`test_config.json`** tunes trajectory strictness (`EXACT`, `IN_ORDER`, `ANY_ORDER`) and multi-run averaging (`num_runs`), and connects local ADK criteria cleanly to **`agents-cli eval`** threshold gates.

## What This Document Covers

1. **Three Entry Points Over One Eval Engine:** Choosing between interactive `adk web`, scripted `adk eval`, and Python `pytest` (`AgentEvaluator.evaluate`).
2. **The Two Local Unbilled Reference Metrics:** How `tool_trajectory_avg_score` and `response_match_score` (ROUGE-1) score steps and answers without cloud judge calls—plus their built-in defaults (`1.0` and `0.8`).
3. **Tuning Strictness in `test_config.json` & Multi-Run Averaging:** Selecting `EXACT`, `IN_ORDER`, or `ANY_ORDER` trajectory matching and handling nondeterminism with `num_runs`.
4. **Alignment With `agents-cli eval` (`google-agents-cli-eval` & `adk-eval`):** Mapping `test_config.json` pass bars into `eval_config.yaml` and semantic multi-turn metrics.
5. **Applying These Principles From Scratch in Any New Project:** Practical workflow for fast local inner-loop grading and non-flaky CI thresholds.

---

## 1. Three Ways to Run One Shared Eval Engine

Every entry point executes your identical dataset against the same underlying ADK evaluation engine and `test_config.json` thresholds—pick the runner matched to your moment in the dev workflow:

| Entry Point | Interface / Example | Best For |
| :--- | :--- | :--- |
| **`adk web`** | Interactive web UI (`Eval` tab) | Side-by-side visual debugging of actual vs. expected responses and tool trajectories, plus tuning thresholds interactively. |
| **`adk eval`** | `adk eval path/to/support_agent path/to/support.evalset.json --config_file_path=test_config.json` | Scripted CLI runs and automated Continuous Integration (CI) checks. |
| **`pytest` (`AgentEvaluator`)** | `await AgentEvaluator.evaluate(agent_module="support_agent", eval_dataset_file_path_or_dir="tests/support.test.json")` | Embedding agent behavior regressions directly inside Python `pytest` suites alongside normal code tests. |

```mermaid
flowchart TB
    E1["adk web\n(Interactive Debugging)"] --> Engine["Shared ADK Eval Engine\n(Dataset + Criteria)"]
    E2["adk eval CLI\n(Scripted & CI Runs)"] --> Engine
    E3["pytest + AgentEvaluator.evaluate()\n(Test Suite + num_runs)"] --> Engine

    Engine --> M1["tool_trajectory_avg_score\n(Default: EXACT @ 1.0)"]
    Engine --> M2["response_match_score\n(ROUGE-1 Default: 0.8)"]
    M1 & M2 --> Gate{"Compare vs test_config.json\n(Plus Any Explicit Judge Metrics)"}
    Gate -->|"Score >= Threshold"| Pass["PASS Per Case"]
    Gate -->|"Score < Threshold"| Fail["FAIL + Side-by-Side Diff"]
```

---

## 2. The Two Unbilled Local Reference Metrics

Two deterministic/lightweight reference metrics execute locally on your machine with **zero cloud judge billing**, answering *"Did the agent take the right steps and say roughly the right thing?"*:

| Metric Name | What It Grades | How Scoring Works | Implicit Default (No Config) |
| :--- | :--- | :--- | :--- |
| **`tool_trajectory_avg_score`** | Action trajectory (`tool_uses`) | Compares actual tool names and arguments against expected steps; returns `1.0` on match and `0.0` on mismatch. | **`EXACT` match @ `1.0`** |
| **`response_match_score`** | Final answer text | Measures **ROUGE-1** (unigram word overlap) between actual reply and reference `final_response` on a `0`–`1` scale. | **`0.8`** |

> **Critical rule:** Only these two local reference metrics carry defaults (`1.0` and `0.8`). **Every other judge or safety metric requires an explicit threshold**—never assume a hidden default enforces another metric when omitted from config.

---

## 3. Setting Thresholds in `test_config.json` & Handling Variance

A `test_config.json` file controls pass criteria cleanly using either a plain number or an extended dictionary specifying `match_type`:

```json
{
  "criteria": {
    "tool_trajectory_avg_score": {"threshold": 1.0, "match_type": "IN_ORDER"},
    "response_match_score": 0.8
  }
}
```

### Trajectory `match_type` Modes *(Also Shared With BigQuery Analytics)*
- **`EXACT` *(default)*:** Every tool name, argument set, and order matches verbatim—zero extra helper calls permitted.
- **`IN_ORDER`:** All expected tools execute in the specified relative order while allowing extra intervening tool calls.
- **`ANY_ORDER`:** All expected tools execute regardless of ordering.

### Smoothing Nondeterministic Runs (`num_runs`)
Because LLM outputs vary slightly between invocations, `AgentEvaluator.evaluate(...)` accepts **`num_runs`** to repeat each test case multiple times and average the resulting metric scores—preventing a single flaky sample from breaking local CI unexpectedly.

---

## 4. Bridging to `agents-cli eval` Threshold Gates (`google-agents-cli-eval`)

When moving from local ADK reference checks to `agents-cli eval`:
- Port `test_config.json` thresholds explicitly into your **`eval_config.yaml`** (`thresholds` or `--fail-under METRIC=SCORE`). Remember that `eval_config.yaml` with no thresholds fails only on errored cases, not low quality scores.
- Rather than locking brittle literal `tool_uses` order across managed multi-turn evals, prefer **`multi_turn_tool_use_quality`** for flexible step grading alongside `multi_turn_task_success`.
- Inspect every per-case `score` in `artifacts/grade_results/results_<timestamp>.json`—never let a high mean score hide an individual failing conversation.

---

## 5. Applying These Principles From Scratch in Any New Project

To run fast, reliable build-time evaluations in any new ADK project:

1. **Gate Local Edits With Unbilled Reference Metrics First:** Run `tool_trajectory_avg_score` + `response_match_score` inside `pytest` (`AgentEvaluator.evaluate`) on every change before calling slower, billed LLM judges.
2. **Choose the Loosest Valid `match_type`:** Start with `IN_ORDER` or `ANY_ORDER` unless missing or extra helper calls are strictly forbidden bugs (where `EXACT` applies).
3. **Never Leave Thresholds Implicit Outside Reference Metrics:** Explicitly configure thresholds in `test_config.json` (or `eval_config.yaml`) for every judge, hallucination, or safety criterion you add.
4. **Stabilize Flaky Agent Checks With `num_runs`:** Use `num_runs > 1` for stochastic multi-step flows rather than weakening pass thresholds when a single sample varies.
5. **Inspect Side-by-Side Traces on Any Fail (`adk web`):** Open failing local runs in `adk web` immediately to see whether the agent missed a tool parameter or simply paraphrased a valid reply below ROUGE-1 `0.8`.
