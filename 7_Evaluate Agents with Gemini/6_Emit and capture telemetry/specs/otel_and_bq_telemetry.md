# Spec: OpenTelemetry Capture, GCS Offload, and BigQuery Plugin Sink

## Architecture

```mermaid
flowchart TB
    Env[OTel + Runtime Env Vars] --> Agent[ADK Agent Runner]
    Agent --> Span[Invoke Agent Span\nagent.name, description, conversation.id]
    Agent --> Event[Inference Event: gen_ai.client.inference.operation.details\ninput/output messages, system_instructions, tool.definitions]
    Event -->|Text Only| CloudTrace[Cloud Trace + Logs Explorer]
    Event -->|Large / Multimodal| GCS[GCS Bucket JSONL References\nUnder Span Size Limit]
    GCS --> CloudTrace
    Agent -->|BigQueryAgentAnalyticsPlugin\nNon-Blocking Storage Write API| BQ[BigQuery: agent_events\n+ v_llm_request / v_tool_completed]
    CloudTrace -.->|Shared trace_id| BQ
```

## Scenarios

```gherkin
Feature: OpenTelemetry Signal Emission, GCS Offload, and BigQuery Analytics Streaming

  Scenario: OTel environment validation separates text-only capture from multimodal offload
    Given runtime and OTel env configs with and without GCS upload settings
    When validating environment configs for text-only vs multimodal deployments
    Then text-only requires the 3 core variables while multimodal enforces all 6 upload variables

  Scenario: Missing OTel attributes fail silently and strip downstream metric scores
    Given an inference event missing gen_ai.tool.definitions
    When emitting telemetry and running tool-use vs response-quality metrics
    Then emission succeeds without raising an error but tool-use metric scores come back empty

  Scenario: Large multimodal payloads offload to GCS keeping trace spans within size limits
    Given an agent turn containing large image/document payloads and valid GCS offload env vars
    When emitting telemetry through MultimodalOffloadHandler
    Then payloads write to gs:// JSONL references and spans stay under the byte size ceiling

  Scenario: BigQueryAgentAnalyticsPlugin streams correlated trace_id rows to agent_events and views
    Given an ADK runner wired with BigQueryAgentAnalyticsPlugin and valid IAM roles
    When executing an agent turn
    Then agent_events, v_llm_request, and v_tool_completed record rows sharing the Cloud Trace ID

  Scenario: BigQuery outage logs non-blocking errors without failing the agent turn
    Given BigQuery Storage Write API simulated as unavailable
    When the agent executes a user turn
    Then the agent still returns its normal response while the plugin logs a non-fatal write error
```
