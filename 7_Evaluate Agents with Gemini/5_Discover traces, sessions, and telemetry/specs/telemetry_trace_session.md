# Spec: Telemetry Capture, Spans, Traces, and Sessions

## Architecture

```mermaid
flowchart TB
    Config[TelemetryConfig\nCloud Trace + GCS Bucket + Optional SDK Env] -->|Validates Setup| Agent[Instrumented Agent Runtime]
    Agent -->|Disabled Cloud Trace| Empty[0 Recorded Spans/Traces -> Telemetry Gap Alert]
    Agent -->|Enabled Cloud Trace| Spans[Timed Spans\nmodel_call / tool_call]
    Spans --> Trace[Immutable Trace\nSingle Turn]
    Trace --> Session[Multi-Turn Session\nTurn 1..N]

    Trace -->|Trace-Level Eval| SingleCheck[Single Tool / Path Check]
    Session -->|Session-Level Eval| MultiCheck[Context Retention / Assumption Recovery]
    Session -->|Recorded Telemetry| Flywheel[Offline Eval / Online Monitor / Issue Clusters]
```

## Scenarios

```gherkin
Feature: Agent Instrumentation, Spans, Traces, Sessions, and Telemetry Diagnostics

  Scenario: Trace vs Session scope separates single-turn path checks from cross-turn recovery
    Given a multi-turn Session where Turn 1 assumes region 'us-east1' and Turn 2 recovers after user clarifies 'us-west1'
    When Trace-level grading inspects Turn 2 tool parameters while Session-level grading inspects cross-turn assumption recovery
    Then Trace grading scores the single-turn tool call while Session grading evaluates cross-turn recovery

  Scenario: One-time capture prerequisites enforce Cloud Trace, GCS bucket, and SDK setup
    Given TelemetryConfig instances missing Cloud Trace, GCS bucket URI, or SDK project credentials
    When calling validate_prerequisites
    Then missing requirements are explicitly flagged while complete configs pass validation

  Scenario: Disabled Cloud Trace produces empty evaluation state flagged as a telemetry gap
    Given a TelemetryCollector with Cloud Trace disabled across agent invocations
    When diagnosing evaluation readiness and downstream scores
    Then 0 traces are recorded and diagnostics report TELEMETRY_GAP rather than a passing status

  Scenario: Enabled telemetry builds immutable Trace objects from timed model and tool Spans
    Given an instrumented Turn producing a model_call Span and a tool_call Span
    When recording the turn into TelemetryCollector
    Then the resulting Trace is frozen with ordered spans and added cleanly to its parent Session

  Scenario: Downstream offline experiments, clustering, and monitors depend strictly on recorded traces
    Given recorded sessions captured in TelemetryCollector
    When running offline evaluation, issue clustering, and sampled online monitoring
    Then all three consume only recorded traces and match captured Dashboard session and invocation counts
```
