# Spec: Deterministic Metrics, Telemetry, and Ground-Truth Trap

## Architecture

```mermaid
flowchart TB
    Run[Agent Execution Trace & Output] --> Tel[Operational Telemetry\nTTFT / TTLT / Cost / Tool Loops / p90]
    Run --> Det[Deterministic Correctness Checks\nEM / AbsError / Schema / Regex / Lang / CodeExec]
    Run --> Sim[Overlap Similarity\nBLEU-1 Precision / ROUGE-1 Recall]

    Tel & Det --> Gate{CI / Prod Gate}
    Sim -->|Diagnostic Only| Trap[Warn: Single Ground Truth Trap\nParaphrase Penalty & Stuffing Bias]
```

## Scenarios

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
