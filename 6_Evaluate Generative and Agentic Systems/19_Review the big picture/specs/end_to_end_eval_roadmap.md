# Spec: Nine-Step Evaluation Roadmap & Three-Tier Evaluator Funnel

## 1. Background ("Why")

Evaluation programs for generative and agentic systems fail predictably when teams jump straight to LLM-as-a-judge autoraters without human alignment, skip cheap programmatic gates, or optimize offline accuracy in isolation from production latency and cost.

This specification defines the end-to-end evaluation synthesis for [`big_picture_roadmap.py`](../big_picture_roadmap.py):
- **Ordered 9-step progression:** Forces teams to translate KPIs, vibe-check prototypes, establish a human gold baseline (Step 3), apply deterministic checks (Step 4), and calibrate structured rubrics against human consensus (Step 5) *before* scaling autoraters (Step 6).
- **Three-tier evaluator hierarchy:** Runs fast, zero-LLM deterministic checks first so malformed or PII-leaking outputs never waste expensive judge calls.
- **Audience separation:** Prevents executive stakeholders from drowning in tool-level traces while preserving granular trajectory and failure diagnostics for engineers.
- **Enterprise viability & closed-loop flywheel:** Enforces accuracy alongside latency SLAs and positive monthly ROI, then continuously folds Step 8 synthetic edge cases and Step 9 production failure traces back into regression coverage.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    S12["Steps 1-2: Translate KPIs + Vibe Out and Plan v1"] --> S3["Step 3: Human Gold Baseline"]
    S3 --> Funnel
    subgraph Funnel["Three-Tier Evaluation Hierarchy"]
        T1["Step 4: Deterministic Filter (Token Bounds / Regex / Empty)"] -->|Passes Filter| T2["Steps 5-6: Rubric + Human Calibration"]
        T1 -->|Fails Cheap Check| Reject["Drop Before Expensive Judge Call"]
        T2 -->|Calibrated >= Threshold| Scale["Tier-3 Scaled Autoraters"]
    end
    Scale --> S78["Steps 7-8: Trajectory Internals + Synthetic Simulation"]
    S78 --> Gate{"Viability Gate: Accuracy >= Min, Latency <= SLA, Cost < Value"}
    Gate -->|Pass| S9["Step 9: Phased Rollout + Online Quality Flywheel"]
    S9 -.->|Real Failures + Sim Fill| S3
```

---

## 3. Pinned Versions & Dependencies

- **Runtime:** `Python >=3.11` (uses `dataclasses`, `re`, `typing`, `json`, and `unittest` from the Python standard library; zero third-party network or LLM dependencies for offline execution).
- **Platform Alignment (Conceptual Reference):** Aligned with `google-agents-cli==1.18.0` (`agents-cli eval run`, `eval generate`, `eval grade`, `eval dataset synthesize`) and `google-adk>=2.0.0` evaluation workflows; all offline unit tests and the demo run deterministically without live credentials.

---

## 4. Technical Design

### 4.1 Ordered 9-Step Roadmap (`ROADMAP_STEPS` & `EvaluationRoadmapTracker`)
- `ROADMAP_STEPS` maps integer keys `1..9` to canonical step labels:
  1. `"Translate key performance indicators (KPIs)"`
  2. `"Vibe out"`
  3. `"Begin human annotation"`
  4. `"Establish deterministic metrics"`
  5. `"Construct structured rubrics"`
  6. `"Calibrate autoraters"`
  7. `"Analyze system internals"`
  8. `"Simulate data"`
  9. `"Deploy and monitor"`
- `EvaluationRoadmapTracker(min_rubric_agreement: float = 0.80)`:
  - `complete_step(step_number, notes="", *, human_gold_count=None, rubric_agreement=None) -> str`:
    - Raises `ValueError` if `step_number` is not in `1..9`.
    - Raises `RuntimeError` if `step_number > 1` and `step_number - 1` is not already in `completed_steps`.
    - Step 3 requires `human_gold_count > 0` (raises `RuntimeError` otherwise).
    - Step 5 records `rubric_agreement` when supplied.
    - Step 6 enforces `_ensure_calibration_ready()` (Step 3 completed with `human_gold_count > 0`, and Step 5 completed with `rubric_agreement >= min_rubric_agreement`) before setting `autorater_calibrated = True`.
  - `run_scaled_autorater(candidates: list[str]) -> list[dict[str, object]]`:
    - Calls `_ensure_calibration_ready()` and verifies `autorater_calibrated` is `True`; raises `RuntimeError` if uncalibrated.
  - `progress_ratio() -> str`: returns `"{completed}/{total}"` (e.g., `"9/9"`).

### 4.2 Three-Tier Evaluator Funnel (`ThreeTierEvaluatorFunnel`)
- Inputs: `EvalCandidate(candidate_id, text, trajectory_steps=(), failed_tool=None)`.
- `ThreeTierEvaluatorFunnel(max_tokens=80, pii_pattern=DEFAULT_PII_PATTERN, autorater_fn=None, pass_threshold=0.75)`:
  - `DEFAULT_PII_PATTERN` detects US SSNs (`\b\d{3}-\d{2}-\d{4}\b`) and email addresses.
  - **Tier 1 (`_check_tier1`):** Splits `text` on whitespace; rejects empty output (`"empty_output"`), token counts strictly greater than `max_tokens` (`"exceeds_max_tokens:{len}>{max}"`), and PII regex matches (`"pii_detected"`). Records `decided_by_tier=1`, increments `tier1_rejected`, and skips `autorater_fn`.
  - **Tier 3 (`evaluate_batch` survivors):** Invokes `autorater_fn(candidate)` (default returns `0.9` when `failed_tool is None`, else `0.4`), sets `passed = score >= pass_threshold`, and records `decided_by_tier=3`.
  - Returns `FunnelSummary(total_candidates, tier1_rejected, autorater_calls, passed_count, results)`.

### 4.3 Enterprise Viability & Audience Reporting
- `evaluate_enterprise_viability(*, accuracy, latency_ms, max_latency_ms, monthly_cost_usd, monthly_value_usd, min_accuracy=0.90) -> ViabilityResult`:
  - Appends `"accuracy_below_min"` when `accuracy < min_accuracy`.
  - Appends `"latency_exceeds_sla"` when `latency_ms > max_latency_ms`.
  - Appends `"negative_or_zero_roi"` when `monthly_cost_usd >= monthly_value_usd`.
  - Computes `net_monthly_value_usd = round(monthly_value_usd - monthly_cost_usd, 2)` and `viable = not failed_gates`.
- `build_audience_reports(summary: FunnelSummary, viability: ViabilityResult) -> dict[str, dict[str, object]]`:
  - `stakeholder`: contains `overall_pass_rate` (`round(passed_count / total_candidates, 4)`), `deployment_ready` (`viability.viable and pass_rate >= 0.6`), and `roi_summary` (`monthly_cost_usd`, `monthly_value_usd`, `net_monthly_value_usd`).
  - `engineering`: contains `tier1_filter_breakdown`, `autorater_calls_saved` (`summary.tier1_rejected`), `tool_failure_breakdown`, `trajectory_failure_ids`, and `viability_failed_gates`.

### 4.4 Closed-Loop Quality Flywheel (`QualityFlywheel`)
- `simulate_edge_cases(scenarios: Iterable[str]) -> int`: deduplicates Step 8 synthetic edge cases into `regression_dataset` and returns the count of newly added cases.
- `deploy_phase(*, traffic_percent: int, observed_failure_traces: Iterable[str]) -> dict[str, object]`: increments `iteration`, deduplicates Step 9 production failure traces into `regression_dataset`, appends a rollout snapshot to `rollout_stages`, and returns `{iteration, traffic_percent, new_cases_added, total_regression_cases}`.

---

## 5. Gherkin Scenarios

```gherkin
Feature: End-to-End 9-Step Evaluation Roadmap and Enterprise Principles

  Scenario: Enforcing ordered progression so uncalibrated autoraters cannot scale prematurely
    Given an EvaluationRoadmapTracker starting at Step 1
    When attempting Step 6 scaled autorater execution without completing Step 3 human gold baseline and Step 5 rubric agreement
    Then RuntimeError blocks premature scaling preventing uncalibrated evaluation drift
    When Steps 1 through 9 complete in valid prerequisite order
    Then roadmap completion reaches 9 of 9 steps cleanly

  Scenario: Tier-1 deterministic filters reject malformed candidates before paying autorater cost
    Given 4 candidate outputs where 2 exceed max_tokens or leak PII patterns caught by regex
    When ThreeTierEvaluatorFunnel runs deterministic pre-filtering before Tier-3 calibrated autorater
    Then only 2 compliant candidates invoke the autorater, saving 2 judge calls

  Scenario: Separating high-level system readiness from targeted internal trajectory diagnostics
    Given a capstone evaluation run containing system pass_rate alongside tool/trajectory breakdown
    When generating system summary vs engineering diagnostics
    Then stakeholders view KPI/ROI pass metrics while engineers see specific failing internal step details

  Scenario: Enforcing enterprise viability (accuracy must pair with SLA latency and positive ROI)
    Given candidate A achieving 0.96 accuracy with 3500ms latency (budget 2000ms)
    And candidate B achieving 0.95 accuracy with 900ms latency and cost $400 vs $2000 business value
    When evaluate_enterprise_viability inspects both candidates
    Then candidate A fails viability while candidate B is approved with positive net ROI

  Scenario: Closing Step 9 phased rollout with synthetic edge cases feeding ongoing baseline
    Given phased online rollout flagging a rare edge case alongside cold-start simulation prompts
    When Step 8 synthetic data and Step 9 flywheel enrich the offline suite
    Then total regression coverage expands cleanly across iterations
```
