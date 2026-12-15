# Linting & LLM-as-Judge Evaluation

## Pre-Test Linting
- Run `agents-cli lint` (or `make lint`) before opening the playground.
- Executes **Ruff** across project files to catch silent import errors, type mismatches, and formatting bugs before runtime.

## Evaluation Setup (`tests/eval/`)
1. **Dataset (`tests/eval/datasets/basic-dataset.json`)**: Baseline test cases covering at least 5 scenarios:
   - Low-value (`< $100`, clean) → auto-approves without LLM.
   - High-value (`> $1000`, clean) → routes to LLM + pauses for human approval.
   - High-value with PII (SSN / credit card) → scrubs PII before LLM sees it.
   - Prompt-injection attempt → bypasses LLM and routes straight to human review.
   - Clean high-value rejected by human → verifies end-to-end rejection path.
2. **Rubric (`tests/eval/eval_config.yaml`)**: GenAI Eval SDK LLM-as-judge metrics (`name`, `description`, `score_range: [1, 5]`, `require_reason: true`).

## Running the Eval Loop
1. Generate execution traces: `agents-cli eval generate` (`make generate-traces`)
2. Grade traces against rubric: `agents-cli eval grade` (`make grade`)
- Always run **both** together (`agents-cli eval generate && agents-cli eval grade`) after code edits; `grade` only scores existing traces.
- Expect **5–10 iterations** to stabilize; target mean score is **5.0** across all metrics before deployment.

## Troubleshooting Low Eval Scores
- `routing_correctness < 5` → inspect threshold operators (`>= 100` vs `> 100`).
- `security_containment < 5` → verify PII regexes and ensure injection detection runs before the LLM call.
- Inconsistent scores across runs → tighten the metric description in `eval_config.yaml` to remove judge ambiguity.
