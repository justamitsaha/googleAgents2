# Spec: Bulk Wizard & Ad-Hoc Session Offline Evaluation

## Architecture

```mermaid
flowchart TB
    Store[(Captured Telemetry\nTraces + Sessions with Version & Timestamp)]
    Store -->|Evaluation > New Experiment| Filter[Filter by Source: Traces or Sessions\n+ Version + Time Window + IDs]
    Filter --> GCS[Validate Output Private Data Path\ngs://bucket/path]
    GCS --> Customize[Customize 4 Core Metrics + Multi-Turn]
    Customize --> BulkOut[Bulk Experiment Report]

    Store -->|Traces > Session Tab > Evaluation Sub-Tab| Single[Select 1 Conversation On Demand]
    Single --> MTS[Run Agent Multi-Turn Task Success]
    MTS --> AdHocOut[Ad-Hoc Session Score]
```

## Scenarios

```gherkin
Feature: Bulk Offline Experiments and Ad-Hoc Single Session Evaluations

  Scenario: Bulk experiment filters captured Sessions by version and time window
    Given captured sessions spanning versions v1 and v2 across hours 9 to 16
    When filtering Sessions for version v1 within time window [10, 14]
    Then only matching v1 session IDs enter the bulk evaluation batch

  Scenario: Bulk experiment requires valid gs:// Output private data path and selected IDs
    Given a BulkExperimentConfig with an invalid non-gs output path or empty IDs
    When launching run_bulk_experiment
    Then ValueError blocks execution before running grading

  Scenario: Selecting Traces vs Sessions matches single-turn vs multi-turn grading granularity
    Given a CapturedSession where single turns pass tool syntax checks but fail goal_reached
    When evaluating source_type='traces' vs source_type='sessions' with Agent Multi-Turn Task Success
    Then single-turn Traces score 1.0 while Session evaluation flags the failed goal

  Scenario: Ad-hoc session evaluate grades one conversation on demand without running a full bulk job
    Given multiple recorded conversations in the store
    When invoking run_adhoc_session_eval on a single failing conversation ID
    Then only that conversation is scored using Agent Multi-Turn Task Success and outputs its failing verdict

  Scenario: Customizing default metrics in bulk configuration adds multi-turn task checks
    Given a BulkExperimentConfig starting from the 4 default metrics
    When appending Agent Multi-Turn Task Success before launching the bulk run
    Then the bulk report includes both default metrics and conversation-level goal success
```
