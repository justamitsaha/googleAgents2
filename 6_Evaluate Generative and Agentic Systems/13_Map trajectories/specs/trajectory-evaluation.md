# Spec: ReAct Trajectory Evaluation & Root-Cause Ranking

## 1. Background ("Why")

Evaluating an agent solely on its final text reply misses how the answer was produced. Two agents can emit the exact same final response while behaving very differently internally:

- **Fragile recovery stays hidden:** An agent that calls a tool with bad parameters, hits an internal error, and retries before stumbling onto the right answer still passes final-answer checks. In production, those hidden faults inflate latency, burn extra tokens and tool calls, and make the system brittle to small prompt or tool changes.
- **Process alignment needs multiple lenses:** Strict exact-sequence matching catches any deviation from a golden path, while in-order subsequence coverage and tool/argument precision and recall distinguish harmless extra lookups from missing or wrong tool calls.
- **Failure categorization enables targeted hill climbing:** Tracking internal error rates, step efficiency, and consecutive identical calls (loop stagnation), and grouping failures into root-cause buckets (`tool_misuse`, `argument_mismatch`, `loop_stagnation`, `reasoning_error`), turns noisy execution logs into a prioritized fix queue.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library only: `collections`, `dataclasses`, `json`, `typing`, `unittest`)
- **Offline Evaluation Thresholds & Rules (Pinned Defaults):**
  - `loop_stagnation_detected`: `True` when two or more consecutive action steps share identical `(tool_name, sorted_tool_args)` signatures.
  - `fragile_recovery`: `True` when `final_answer_correct` is `True` and either `error_steps > 0` or `len(action_steps) > len(golden.expected_actions)`.
  - `step_efficiency`: `round(min(1.0, len(golden_sig) / max(1, len(actual_sig))), 4)`.
- **Production ADK Evaluation Context:** Compatible with `google-agents-cli` (`1.18.0`+) `agents-cli eval run` / `agents-cli eval generate` / `agents-cli eval grade` multi-turn trace evaluation using `multi_turn_trajectory_quality`, `multi_turn_tool_use_quality`, and `multi_turn_task_success` (and `agents-cli eval analyze` to cluster failures). In production ADK evals, prefer rubric-based trajectory metrics over rigid fixed call lists when valid paths may reorder steps, while deterministic checks like this module catch loops, internal errors, and regression spikes offline.

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `ReActStep` | Immutable step record | Frozen dataclass with `step_index`, `kind` (`"thought" \| "action" \| "observation" \| "final_answer"`), `content`, optional `tool_name`, `tool_args`, and `had_error: bool = False`. |
| `AgentTrajectory` | Immutable execution trace | Frozen dataclass capturing `trace_id`, `query`, `steps: tuple[ReActStep, ...]`, and `final_answer`. |
| `GoldenTrajectory` | Reference target | Frozen dataclass holding `expected_actions: tuple[tuple[str, dict[str, Any]], ...]` and `expected_answer_substring`. |
| `_canonical_action(step)` / `_canonical_expected(name, args)` | Signature normalizer | Produces `(tool_name, tuple(sorted(args.items())))` so argument order does not affect equality or counting. |
| `evaluate_trajectory(trajectory, golden)` | Single-trace evaluator | Filters `kind == "action"` steps and returns a metrics dict with `trace_id`, `final_answer_correct`, `exact_action_match`, `in_order_golden_coverage`, `tool_precision`, `tool_recall`, `total_steps`, `action_count`, `internal_error_rate`, `step_efficiency`, `loop_stagnation_detected`, `fragile_recovery`, and `failure_categories`. |
| `prioritize_hill_climb_fixes(trajectories, golden)` | Batch root-cause ranker | Aggregates `failure_categories` across `trajectories` using `Counter` and returns `[{"category": cat, "count": cnt}, ...]` sorted descending by frequency. |

**Evaluation Invariants:**
1. All trajectory scoring, loop detection, and failure ranking run deterministically offline without external LLM or network calls.
2. `in_order_golden_coverage` uses a greedy two-pointer subsequence match, guaranteeing `in_order_golden_coverage == 1.0` when all golden actions appear in relative order even with extra intermediate tool calls.
3. `tool_precision` and `tool_recall` compare canonical `(tool_name, sorted_args)` multisets (`Counter`), separating extra harmless lookups (`tool_recall == 1.0`, `tool_precision < 1.0`) from missing or wrong-argument calls.
4. `failure_categories` appends `"loop_stagnation"` on consecutive identical actions, `"tool_misuse"` when `error_steps > 0` or an unexpected tool name is called, `"argument_mismatch"` when `error_steps > 0` with no loop stagnation and only expected tool names, and `"reasoning_error"` when none of the above triggered yet `not (exact_match and final_ok)`.

## 5. Gherkin Scenarios

```gherkin
Feature: ReAct Trajectory Mapping, Alignment Scoring, Fragile Recovery Detection, and Root-Cause Triage

  Scenario: Evaluating the 7-step sales analysis golden trajectory cleanly
    Given the 7-step sales trajectory calling calculate_date_offset(days=1) then historical_sales(item_id="A17", date="2026-01-26")
    When compared against the golden trajectory
    Then exact_action_match is True, tool precision and recall equal 1.0, internal_error_rate is 0.0, and fragile_recovery is False

  Scenario: Detecting fragile recovery when final answer succeeds despite internal errors and retries
    Given a trajectory that passes wrong args first, hits an error, retries, and still returns "4882 units"
    When evaluate_trajectory runs
    Then final_answer_correct is True while exact_action_match is False, internal_error_rate > 0, and fragile_recovery is True

  Scenario: Comparing exact sequence match vs in-order subsequence match and parameter accuracy
    Given an extra harmless lookup inserted between two valid golden actions with exact arguments
    When evaluate_trajectory compares strict exact match vs in-order subsequence coverage
    Then exact_action_match is False while in_order_golden_coverage equals 1.0 and tool_recall equals 1.0 with precision < 1.0

  Scenario: Measuring general trajectory characteristics including loop stagnation
    Given a trace invoking calculate_date_offset(days=1) three identical consecutive times
    When evaluating general trajectory characteristics
    Then loop_stagnation_detected is True and step_efficiency drops below 1.0

  Scenario: Categorizing trajectory failures to prioritize hill-climbing fixes
    Given a batch of traces exhibiting repeated tool_misuse, loop_stagnation, and reasoning_error failures
    When prioritize_hill_climb_fixes aggregates failure counts across the batch
    Then root causes are ranked descending by frequency for targeted hill climbing
```
