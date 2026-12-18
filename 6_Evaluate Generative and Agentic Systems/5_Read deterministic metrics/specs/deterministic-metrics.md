# Spec: Deterministic Metrics, Telemetry, and Ground-Truth Trap

## 1. Background ("Why")

Evaluating generative and agentic systems solely with LLM-as-a-judge autoraters is slow, expensive, and unnecessary for properties that can be measured deterministically. Before invoking semantic judges, engineering teams need fast, repeatable, zero-LLM-cost signals to catch infrastructure bottlenecks, runaway costs, contract violations, and security leaks:

- **Operational telemetry** measures runtime execution behavior (speed, cost, and reliability—not semantic answer quality) with near-zero overhead for CI and production alerts. Tracking **TTFT**, **TTLT**, modality-specific LLM and external tool costs, token bloat, tool-call loops, and slow p90 tool bottlenecks exposes runaway agent loops and high-latency, low-value tools immediately.
- **Deterministic correctness checks** provide 100% repeatable binary or numeric pass/fail gates whenever outputs have a single oracle or strict specification (labels, refund math, JSON schemas, regex format/PII rules, language heuristics, and unit-tested generated code), avoiding LLM nondeterminism entirely.
- **Overlap similarity metrics** (`BLEU`, `ROUGE`, `METEOR`, `BERTScore`) are fast and repeatable for translation or sanity baselines, but suffer from the **single ground truth trap**: anchoring to one reference penalizes accurate paraphrases that use synonyms while rewarding keyword-stuffed gibberish. Treating overlap similarity as diagnostic-only prevents broken CI gates on open-ended prose.

## 2. Visual Architecture

```mermaid
flowchart TB
    Run["Agent Execution Trace & Output"] --> Tel["Operational Telemetry\nTTFT / TTLT / Cost / Tool Loops / p90"]
    Run --> Det["Deterministic Correctness Checks\nEM / AbsError / Schema / Regex / Lang / CodeExec"]
    Run --> Sim["Overlap Similarity\nBLEU-1 Precision / ROUGE-1 Recall"]

    Tel & Det --> Gate{"CI / Prod Gate"}
    Sim -->|"Diagnostic Only"| Trap["Warn: Single Ground Truth Trap<br/>Paraphrase Penalty & Stuffing Bias"]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library only: `collections.Counter`, `dataclasses`, `json`, `math`, `re`, `typing`, `unittest`)
- **External Packages / Network Calls:** None (`0` LLM calls; 100% offline deterministic evaluation)
- **Default Telemetry & Thresholds:**
  - `tool_loop_threshold = 5` (flags turns with `len(turn.tool_calls) >= tool_loop_threshold`)
  - p90 tool-pruning heuristic: `slow_share >= 0.80` across slow p90 turns and `useful_share <= 0.15` across all turns
  - `exact_match(..., normalize=True)` whitespace-collapsing and lowercase normalization enabled by default

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `ToolInvocationTrace` | Frozen dataclass for one tool call | Captures `tool_name`, `latency_ms`, `cost_usd`, `success`, and `contributed_to_success=True` |
| `TurnTelemetry` | Frozen dataclass for one agent turn | Captures `turn_id`, `ttft_ms`, `ttlt_ms`, `prompt_tokens`, `completion_tokens`, `modality`, `llm_cost_usd`, `inter_turn_delay_s`, `host_cpu_pct`, and `tool_calls` |
| `TelemetryAnalyzer.aggregate()` | Operational telemetry aggregator | Computes `turn_count`, `avg_ttft_ms`, `p90_ttlt_ms`, `total_tokens`, `total_cost_usd`, `cost_by_modality_usd`, `external_tool_cost_usd`, `tool_success_rate`, `loop_detected_turns`, and `prunable_tools` |
| `exact_match()` | Normalized label equality check | Collapses internal whitespace and lowercases when `normalize=True`; returns `1` or `0` |
| `absolute_error()` | Numeric distance & tolerance check | Returns `abs_error` (4 decimals), `pct_error` (2 decimals, `0.0` when `target == 0`), and `within_tolerance` (`abs_error <= max_error`) |
| `validate_json_schema()` | Strict JSON key & type validator | Verifies key presence and exact types; explicitly rejects `bool` values for `int`/`float` schema fields |
| `regex_check()` | Format & PII guardrail | Enforces `must_match` (`re.search`) and blocks `must_not_match` (`re.findall`), returning `passed`, `matched_required`, and `forbidden_hits` |
| `heuristic_language()` | Stopword-based language detector | Compares lowercase word tokens against `_LANG_STOPWORDS` for `"es"` vs `"en"`, returning `"es"`, `"en"`, or `"unknown"` |
| `execute_python_function_check()` | Sandboxed code execution check | Compiles and runs `fn_name` with restricted `__builtins__` (`abs`, `len`, `max`, `min`, `range`, `round`, `sum`) against `(args, expected)` unit cases |
| `bleu1_precision()` / `rouge1_recall()` / `rouge1_f1()` | Unigram overlap scorers | Computes clipped unigram precision, clipped unigram recall, and harmonic mean over `_WORD_RE` (`[a-z0-9']+`) lowercase tokens |

**Metric & Boundary Invariants:**
1. Empty `turns` passed to `TelemetryAnalyzer.aggregate()` returns `{"turn_count": 0, "prunable_tools": []}` without raising `ZeroDivisionError`.
2. When `tool_total == 0`, `tool_success_rate` defaults cleanly to `1.0`; `p90_ttlt_ms` selects index `min(len(ttlts) - 1, max(0, math.ceil(0.9 * len(ttlts)) - 1))`.
3. `validate_json_schema()` prevents Python's `isinstance(True, int) == True` pitfall by checking `isinstance(val, bool)` before numeric `isinstance(val, (int, float))` checks.
4. `bleu1_precision()` and `rouge1_recall()` return `0.0` on empty candidate or reference token counts, and `rouge1_f1()` returns `0.0` when `p + r == 0`.
5. Release gates combine operational SLA checks (e.g., `p90_ttlt_ms <= budget`) with deterministic checks (e.g., `schema["valid"]`) so either an operational or schema violation fails release.

## 5. Gherkin Scenarios

```gherkin
Feature: Deterministic Metrics, Telemetry, and Similarity Tradeoffs

  Scenario: Computing TTFT, TTLT, multi-modal + tool costs, tool loops, and p90 pruning signals
    Given multi-turn runtime traces containing token counts, modality costs, tool latency, and p90 slow flags
    When TelemetryAnalyzer aggregates the traces
    Then avg TTFT, p90 TTLT, total LLM + tool cost, and looped turns (> threshold tool calls) are reported
    And a heavy tool dominating p90 latency with < 5% task contribution is flagged for pruning

  Scenario: Executing all six deterministic correctness checks
    Given outputs for classification label, refund math, JSON object, email/card regex, Spanish text, and Python code
    When exact_match, absolute_error, validate_json_schema, regex_check, heuristic_language, and execute_code run
    Then normalized EM returns 1, refund absolute error equals 0.50, JSON schema enforces exact float vs bool types, regex catches leaks, language detects "es", and code execution passes test cases

  Scenario: Reproducing the single ground truth trap on customer support summaries
    Given reference "Customer requested a refund for a damaged shirt. Refund approved."
    And valid paraphrase Output A plus keyword-stuffed gibberish Output B
    When ROUGE-1 recall and unigram overlap score both outputs against the reference
    Then Output B achieves higher reference overlap than accurate Output A demonstrating the single ground truth trap

  Scenario: Enforcing combined operational SLA and deterministic correctness gates
    Given an agent response failing TTLT latency SLA OR failing schema compliance
    When evaluate_release_checks runs
    Then release gate fails identifying both operational and deterministic violations

  Scenario: Guaranteeing identical repeatability across back-to-back deterministic evaluations
    Given fixed traces and outputs evaluated twice sequentially
    Then every deterministic metric returns bit-for-bit identical scores without LLM calls
```
