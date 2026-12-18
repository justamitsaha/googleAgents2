# Spec: Trace Ground Truth & Root-Turn Backtracking

## 1. Background ("Why")

Evaluation scores and LLM-judge rationales are summaries, not primary evidence. When an agent fails a multi-turn evaluation—or passes/fails unexpectedly—teams often waste time tweaking judge prompts or patching the final response turn where the symptom appeared.

Two principles drive trace-based debugging:

1. **Traces are ground truth, judges are fallible:** A trace (`Traces` tab or multi-turn `Session view` in Vertex AI / Agent Engine, or local OpenTelemetry spans exported via `agents-cli`) records exact user prompts, ordered tool calls with arguments, and emitted text. Auditing a metric score against the trace distinguishes a **real behavior failure** from a **noisy judge false negative** (or **false positive**).
2. **Symptoms appear downstream; causes live upstream:** In multi-turn tool-using agents, an early unconfirmed assumption poisons every subsequent turn. Patching the symptom turn only masks the surface wording; walking backward turn by turn isolates the earliest decision (**root turn**) that forced the wrong execution path so the instruction or tool schema can be fixed at the source.

---

## 2. Visual Architecture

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

---

## 3. Pinned Versions & Dependencies

| Component | Version / Constraint | Notes |
|---|---|---|
| Python | `>= 3.11` | Uses `from __future__ import annotations`, frozen `dataclasses`, and PEP 585/604 type annotations |
| Standard Library | `dataclasses`, `json`, `unittest` | Zero external runtime or network dependencies for offline trace simulation and testing |
| Google Cloud / ADK Context | `google-adk >= 2.0.0`, `google-agents-cli >= 1.18.0` | Conceptual alignment with ADK telemetry traces, `Traces` / `Session view`, and `agents-cli eval` / observability workflows |

---

## 4. Technical Design

### Data Models (`trace_debugger.py`)

- **`RecordedToolCall`** *(frozen dataclass)*
  - `name: str` — tool identifier invoked by the agent.
  - `arguments: tuple[tuple[str, str], ...] = ()` — sorted immutable key-value pairs representing recorded call arguments.
  - `RecordedToolCall.of(name: str, arguments: dict[str, str] | None = None) -> RecordedToolCall` — factory normalizing a `dict` into sorted `(key, value)` tuples.
- **`SessionTurn`** *(frozen dataclass)*
  - `turn_number: int` — 1-based turn index within the session.
  - `user_prompt: str` — exact user message for that turn.
  - `tool_calls: tuple[RecordedToolCall, ...]` — ordered tool invocations made during the turn.
  - `response_text: str` — assistant text emitted in the turn.
  - `assumed_entity: str | None = None` — product/entity implicitly or explicitly targeted in the turn.
  - `asked_clarification: bool = False` — whether the agent asked a clarifying question instead of guessing.
- **`SessionTraceLog`** *(frozen dataclass)*
  - `session_id: str`
  - `turns: tuple[SessionTurn, ...]`
  - `replay() -> list[dict[str, object]]` — returns turn-by-turn dicts with keys `"turn"`, `"prompt"`, `"tools"` (`[{"name": ..., "args": {...}}]`), and `"response"` in chronological order.
- **`BacktrackReport`** *(frozen dataclass)*
  - `session_id: str`
  - `symptom_turn: int | None` — latest turn targeting the wrong entity (`None` when healthy or empty).
  - `root_turn: int | None` — earliest turn targeting the wrong entity (`None` when healthy or empty).
  - `propagated_turns: tuple[int, ...]` — intermediate wrong-entity turns strictly between `root_turn` and `symptom_turn`, in chronological order.
  - `root_cause_detail: str`
  - `actionable_fix: str`

### Core Functions & Invariants

1. **`_turn_targets_wrong_entity(turn: SessionTurn, actual_entity: str) -> bool`**
   - Returns `True` if `turn.assumed_entity is not None and turn.assumed_entity != actual_entity`.
   - Otherwise inspects each `RecordedToolCall` in `turn.tool_calls` for argument keys `"type"`, `"service"`, or `"product"`; returns `True` if any present value `!= actual_entity`.
2. **`backtrack_to_root_turn(session_log: SessionTraceLog, *, actual_entity: str) -> BacktrackReport`**
   - Empty `session_log.turns` returns `symptom_turn=None`, `root_turn=None`, `propagated_turns=()`, and guidance to capture telemetry.
   - Walks `reversed(session_log.turns)` to collect wrong-entity turns from symptom back to root.
   - When no turns target a wrong entity, returns `symptom_turn=None`, `root_turn=None`, `propagated_turns=()` without fabricating a fault.
   - Otherwise sets `symptom_turn` to the latest wrong turn, `root_turn` to the earliest wrong turn, `propagated_turns` to intermediate wrong turns in ascending order, and generates an actionable fix anchored on the first tool called in `root_turn` (`"unknown_tool"` if `root.tool_calls` is empty).
3. **`audit_judge_score(session_log: SessionTraceLog, *, actual_entity: str, judge_score: float, pass_threshold: float = 0.75) -> str`**
   - Evaluates trace health (`backtrack_to_root_turn(...).root_turn is None`) against judge outcome (`judge_score >= pass_threshold`, inclusive boundary):
     - Healthy trace + `judge_score >= pass_threshold` -> `"CONFIRMED_PASS"`
     - Healthy trace + `judge_score < pass_threshold` -> `"NOISY_JUDGE_FALSE_NEGATIVE"`
     - Unhealthy trace + `judge_score >= pass_threshold` -> `"NOISY_JUDGE_FALSE_POSITIVE"`
     - Unhealthy trace + `judge_score < pass_threshold` -> `"REAL_BEHAVIOR_FAILURE"`
4. **`ClarifyingSupportAgent`** *(simulation model)*
   - `clarify_ambiguous_product: bool = False`
   - `handle_incident(*, session_id: str, clarifying_reply: str = "cloud_sql") -> SessionTraceLog`
     - When `clarify_ambiguous_product=False`: produces a 3-turn Compute Engine wrong-product trace (Turn 1 calls `lookup_resource(type="compute")`, Turn 2 calls `get_logs(service="compute")`, Turn 3 emits `"Your VM looks healthy, try restarting it."`).
     - When `clarify_ambiguous_product=True`: Turn 1 asks a clarifying question with `tool_calls=()`, `assumed_entity=None`, `asked_clarification=True`; Turn 2 uses `clarifying_reply` to call `lookup_resource(type=clarifying_reply)` and `get_logs(service=clarifying_reply)` cleanly.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Trace Ground Truth Inspection and Backward Root-Turn Debugging

  Scenario: Backtracking from symptom turn isolates Turn 1 as the wrong-product root cause
    Given a 3-turn Cloud SQL incident where the agent assumes Compute Engine in Turn 1, pulls Compute logs in Turn 2, and gives VM advice in Turn 3
    When running backtrack_to_root_turn for actual_entity cloud_sql
    Then Turn 3 is marked as the symptom_turn, Turn 2 as propagated, and Turn 1 as the root_turn with a clarification fix

  Scenario: Auditing judge scores against trace ground truth separates noisy judges from real bugs
    Given two traces where session A exhibits the Compute Engine wrong-product bug and session B asks first and queries cloud_sql
    When a noisy judge scores both sessions at 0.20 (failing)
    Then trace audit classifies session A as REAL_BEHAVIOR_FAILURE and session B as NOISY_JUDGE_FALSE_NEGATIVE

  Scenario: Adding clarification instruction resolves the root turn and fixes downstream turns
    Given a ClarifyingSupportAgent toggled from clarify_ambiguous_product=False to True
    When handling an ambiguous 'my instance is down' incident followed by 'Cloud SQL'
    Then the fixed agent asks first in Turn 1 and invokes lookup_resource(type='cloud_sql') cleanly

  Scenario: Trace inspection handles healthy sessions without inventing false root causes
    Given a session where every tool call matches actual_entity cloud_sql
    When running backtrack_to_root_turn
    Then root_turn is None confirming no path failure occurred in the trace

  Scenario: Turn-by-turn replay exposes exact tool arguments across the session
    Given a multi-turn SessionTraceLog
    When replaying recorded turns in order
    Then every turn preserves prompt text, ordered RecordedToolCall arguments, and response strings
```
