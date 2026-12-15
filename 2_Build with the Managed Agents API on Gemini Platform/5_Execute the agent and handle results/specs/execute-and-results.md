# Execute Agent & Handle Results Specification

## 1. Background
- **Purpose**: Model asynchronous Data Plane execution (`background=True`, `store=True`), safe reverse-scan answer extraction, SSE streaming with drop-resilient polling fallback, `response_format` structured output, and `usage` capture (`thought_tokens`) from the stream's `completed` event.

## 2. Stream-First + Poll-Fallback Flow

```mermaid
sequenceDiagram
    participant Client
    participant DataPlane as Interactions Data Plane (Server-Side)

    Client->>DataPlane: interactions.create(agent, input, background=True, store=True, response_format=DeclineReport)
    DataPlane-->>Client: SSE created (run.id, status="in_progress")
    DataPlane-->>Client: SSE start -> delta -> stop (steps: model_output / function_call / function_result)
    alt Stream completes normally
        DataPlane-->>Client: SSE completed (includes usage: input, output, thought_tokens)
    else Connection drops mid-stream
        DataPlane-->>DataPlane: Continues server-side to status="completed"
        Client->>DataPlane: Poll client.interactions.get(run.id) until completed
        DataPlane-->>Client: Stored run.steps (usage absent on polled run)
        Client->>Client: Scan reversed(run.steps) for non-empty model_output -> parse DeclineReport
    end
```

## 3. Gherkin Scenarios

```gherkin
Feature: Executing the Agent and Handling Results

  Scenario: Synchronous agent call without background=True is rejected
    Given an assembled agent on the data plane
    When interactions.create is called with background=False
    Then the platform rejects the call

  Scenario: Reverse-scan safely skips a trailing empty model_output step
    Given a completed run whose final step is an empty model_output
    When extracting the final answer
    Then scanning reversed(run.steps) returns the last non-empty model_output text

  Scenario: Streaming emits lifecycle events and usage with thought_tokens on completed
    Given a stored background run executed via streaming
    When consuming all SSE events without interruption
    Then events appear in order: created, step start/delta/stop, and completed
    And the completed event contains usage with thought_tokens

  Scenario: Dropped stream falls back to polling stored run.id
    Given a background run with store=True whose SSE stream drops mid-run
    When the client falls back to polling by run.id
    Then polling completes once server-side execution finishes and yields the final answer
    And usage is absent on the polled run object

  Scenario: response_format constrains output to typed DeclineReport schema
    Given a background run with response_format=DeclineReport
    When parsing the extracted answer
    Then it validates into a typed DeclineReport instance
```
