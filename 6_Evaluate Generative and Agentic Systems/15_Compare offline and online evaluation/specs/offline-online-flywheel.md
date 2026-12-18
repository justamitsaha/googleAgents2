# Spec: Offline–Online Evaluation & Five-Step Quality Flywheel

## 1. Background ("Why")

Evaluating generative and agentic systems cannot rely solely on either offline test suites or live production monitoring:

- **Offline evaluation** runs in an isolated development environment against static golden datasets. It provides fast, repeatable **hill climbing** on prompts, tools, and agent flows with strong privacy/compliance control and zero risk to real users—but static datasets inevitably drift from real-world usage and cannot observe live business conversions or emergent edge cases.
- **Online evaluation** observes real production traffic, business KPIs (such as conversion rate), and user signals (thumbs up/down, sentiment, manual escalations, turn counts). It discovers emergent failures and true KPI impact—but feedback is statistically noisy at low volumes, subject to privacy/compliance constraints, requires A/B or shadow infrastructure, and exposes real users if unverified candidates ship directly.

Therefore, deterministic guardrails and gates must sit outside the LLM to connect both worlds via the **Five-Step Quality Flywheel**:

1. Never allow an agent build to reach live A/B or shadow traffic without first passing the offline golden gate (`OfflineEvaluationGate`).
2. Continuously capture online failures (long turns, negative sentiment, manual escalations, thumbs down, autorater flags), redact PII (such as email addresses) before data crosses into dev storage, and deduplicate by `failure_signature` into the offline golden dataset.
3. Expose blindspots in the current production build, hill-climb safely offline, and require minimum per-arm sample sizes (`min_samples_per_arm`) before declaring an online A/B winner.

---

## 2. Visual Architecture

```mermaid
flowchart LR
    Gold[("Offline Golden Dataset")] --> Off["Offline Evaluation: Fast Safe Hill Climbing"]
    Off -->|"Fail Gate (PermissionError)"| Hill["Refine Prompts / Tools / Flows"] --> Off
    Off -->|"Pass Offline Gate"| Deploy["Deploy via A/B or Shadow"]
    Deploy --> On["Online Evaluation: Live Traffic Telemetry + KPIs + Thumbs"]
    On -->|"Step 1: Capture Failures"| Ext["Step 2: Sanitize PII & Extract Edge Cases"]
    Ext -->|"Step 3: Deduplicate & Enrich"| Gold
    On -->|"Step 5: Verify Sample Size, Lift & Zero Regression"| Conf["Stable Release"]
```

---

## 3. Pinned Versions & Dependencies

This lesson's reference implementation uses Python's standard library only so all unit tests and demo runs execute deterministically offline with zero external network calls or API credentials.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `dataclasses`, `re`, `json`, `unittest`, and PEP 604 union syntax `bool | None`).
- **External Runtime Dependencies:** None (offline standard-library model).
- **Course Ecosystem Alignment (for live ADK / `agents-cli` projects):** `google-adk` (ADK 2.0 conventions) and `google-agents-cli` (`agents-cli eval run`, `agents-cli eval generate`, `agents-cli eval grade`, `eval_config.yaml`, `datasets/*.json`).

---

## 4. Technical Design

### 4.1 Data Models (`quality_flywheel.py`)

1. **`_EMAIL_RE`:** Compiled regex `r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"` used to redact email PII into `"[REDACTED_EMAIL]"` before storing online queries in offline golden datasets.
2. **`GoldenCase` (frozen dataclass):**
   - `case_id: str`
   - `failure_signature: str`
   - `query: str`
   - `expected_capability: str`
3. **`AgentBuild` (frozen dataclass):**
   - `version: str`
   - `supported_capabilities: frozenset[str]`
4. **`OnlineTelemetryRecord` (frozen dataclass):**
   - `session_id: str`
   - `variant: str`
   - `raw_query: str`
   - `turn_count: int`
   - `sentiment_score: float` (`[-1.0, 1.0]`)
   - `manual_escalation: bool`
   - `thumbs_up: bool | None`
   - `autorater_flagged: bool`
   - `converted: bool`
   - `failure_signature: str = "healthy"`
   - `required_capability: str = "standard_qa"`

### 4.2 Component Contracts & Invariants (`quality_flywheel.py`)

1. **`OfflineEvaluationGate(min_pass_rate: float = 0.90)`:**
   - `evaluate(build, golden_suite)` returns `{"version": str, "pass_rate": float, "passed": bool, "failing_cases": list[str]}`.
   - If `golden_suite` is empty, returns `pass_rate=1.0`, `passed=True`, `failing_cases=[]`.
   - Otherwise collects `c.case_id` for every `c` in `golden_suite` where `c.expected_capability not in build.supported_capabilities`.
   - `pass_rate` is `round((len(golden_suite) - len(failing)) / len(golden_suite), 4)`.
   - `passed` is `pass_rate >= self.min_pass_rate` (inclusive threshold).

2. **`QualityFlywheel(max_normal_turns: int = 8, min_healthy_sentiment: float = -0.1)`:**
   - `require_offline_pass_before_deploy(offline_report)`:
     - Raises `PermissionError` if `not offline_report.get("passed")`, blocking live A/B or shadow rollout until offline evaluation passes.
   - `capture_online_failures(records)` *(Step 1)*:
     - Flags a telemetry record if **any** of these five signals trigger:
       1. `rec.turn_count > self.max_normal_turns` (strictly greater than)
       2. `rec.sentiment_score < self.min_healthy_sentiment` (strictly less than)
       3. `rec.manual_escalation` is `True`
       4. `rec.thumbs_up is False` (`None` does not trigger)
       5. `rec.autorater_flagged` is `True`
   - `extract_and_add_to_offline(flagged_records, offline_golden)` *(Steps 2 & 3)*:
     - Tracks `existing_sigs = {case.failure_signature for case in offline_golden}`.
     - Iterates `enumerate(flagged_records, start=1)`: skips records whose `failure_signature` is already in `existing_sigs`.
     - Redacts email PII in `rec.raw_query` using `_EMAIL_RE.sub("[REDACTED_EMAIL]", rec.raw_query)`.
     - Appends `GoldenCase(case_id=f"flywheel-{len(offline_golden) + idx}", failure_signature=rec.failure_signature, query=sanitized_query, expected_capability=rec.required_capability)` in-place to `offline_golden` and records `failure_signature` in `existing_sigs`.
     - Returns `{"added_count": int, "added_case_ids": list[str], "golden_size": int}`.
   - `verify_online_ab_rollout(*, control_records, treatment_records, min_samples_per_arm=20)` *(Step 5 static guard)*:
     - If `len(control_records) < min_samples_per_arm` or `len(treatment_records) < min_samples_per_arm`, returns `{"status": "collecting_traffic", "ready_to_decide": False, "control_n": int, "treatment_n": int}` to prevent premature decisions on noisy low-volume feedback.
     - Otherwise computes 4-decimal rounded conversion rates (`converted`) and manual escalation rates (`manual_escalation`) for both arms.
     - Sets `improved = trt_conv > ctrl_conv and trt_esc <= ctrl_esc` (strict conversion lift with zero escalation regression).
     - Returns `{"status": "verified_winner" if improved else "no_lift_or_regression", "ready_to_decide": True, "conversion_lift": float, "escalation_delta": float, "deploy_treatment": bool}`.

### 4.3 End-to-End Walkthrough (`quality_flywheel_demo.py`)

- `run_demo()` runs one complete cycle of the 5-step Quality Flywheel:
  1. `v1` (`{"standard_qa"}`) passes the initial 2-case offline golden suite (`pass_rate = 1.0`).
  2. Production telemetry logs `prod-1` (11 turns, sentiment `-0.4`, manual escalation, thumbs down, autorater flag, `promo_stack_bug`, email PII `bob@cymbal.example`) alongside healthy `prod-2`.
  3. `capture_online_failures` flags `prod-1`; `extract_and_add_to_offline` redacts the email to `"[REDACTED_EMAIL]"` and appends 1 new case into `golden_set`.
  4. Re-evaluating `v1` exposes the blindspot (`pass_rate = 0.6667`), causing `require_offline_pass_before_deploy` to raise `PermissionError` (`v1_redeploy_blocked = True`).
  5. Step 4 hill-climbs `v2` (`{"standard_qa", "promo_stacking"}`) offline to `pass_rate = 1.0`.
  6. Step 5 checks an early A/B batch (`5` samples/arm < `20` -> `"collecting_traffic"`) and a mature A/B batch (`30` samples/arm -> `"verified_winner"`, `conversion_lift = 0.3`, `escalation_delta = -0.1667`, `deploy_treatment = True`).

---

## 5. Gherkin Scenarios

```gherkin
Feature: Offline vs Online Evaluation Gatekeeping and the Quality Flywheel

  Scenario: Blocking direct production rollout when offline gate fails
    Given an unverified candidate v_untested failing the offline golden pass threshold
    When deploy_candidate attempts rollout to production A/B or shadow evaluation
    Then PermissionError blocks live deployment requiring passing offline evaluation first

  Scenario: Capturing online telemetry failures and sanitizing extracted cases into golden dataset
    Given production telemetry showing normal chats alongside sessions with long turn counts, low sentiment, manual escalation, or autorater flags plus raw email PII
    When capture_online_failures and extract_to_offline run
    Then abnormal sessions are flagged, PII emails are redacted, duplicates are skipped, and new failure cases append cleanly into the offline golden set

  Scenario: Detecting static golden blindspots and completing offline hill climbing
    Given v1 passing 100% of original static golden tests before launch
    When emergent production edge cases enrich the golden set and re-score v1 vs fixed v2
    Then v1 drops below threshold exposing the blindspot while hill-climbed v2 clears the gate safely

  Scenario: Guarding noisy online A/B signals with minimum statistical sample size
    Given a small early online A/B batch with fewer than min_samples_per_arm
    When verify_online_ab_rollout runs
    Then status reports "collecting_traffic" preventing premature decisions on noisy feedback
    When sufficient traffic accumulates showing conversion KPI lift without latency/escalation regressions
    Then rollout status returns "verified_winner"

  Scenario: Confirming end-to-end 5-step Quality Flywheel convergence post-deployment
    Given the enriched dataset fix deployed to production and fresh post-deploy telemetry
    When monitor_post_deploy verifies escalation and autorater failure rates drop
    Then the Quality Flywheel closes cleanly with reduced failure rate and zero regressions
```
