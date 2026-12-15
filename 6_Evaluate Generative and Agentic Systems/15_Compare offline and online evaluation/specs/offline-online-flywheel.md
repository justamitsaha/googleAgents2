# Spec: Offline–Online Evaluation & Five-Step Quality Flywheel

## Architecture

```mermaid
flowchart LR
    Gold[(Offline Golden Dataset)] --> Off[Offline Evaluation\nFast Safe Hill Climbing]
    Off -->|Fail Gate| Hill[Refine Prompts / Tools] --> Off
    Off -->|Pass Offline Gate| Deploy[Deploy via A/B or Shadow]
    Deploy --> On[Online Evaluation\nReal Traffic Telemetry + KPIs + Thumbs Feedback]
    On -->|Step 1: Capture Failures| Ext[Step 2: Sanitize & Extract Edge Cases]
    Ext -->|Step 3: Deduplicate & Enrich| Gold
    On -->|Step 5: Verify Lift + Zero Regression| Conf[Stable Release]
```

## Scenarios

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
