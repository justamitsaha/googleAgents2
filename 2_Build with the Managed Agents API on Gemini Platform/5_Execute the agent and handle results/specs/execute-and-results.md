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

## 3. Pinned Versions
| Component / Contract | Version / Spec | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime (`dataclasses`, `Literal`) for execution simulation |
| Interactions Data Plane | `background=True`, `store=True` | Mandatory async execution + server-side run persistence |
| Streaming Protocol | Server-Sent Events (`created` → `start`/`delta`/`stop` → `completed`) | Carries `UsageMetrics` (`thought_tokens`) on `completed` |

## 4. Technical Design

### Execution Runtime Contracts (`execution_runtime.py`)
1. **`ExecutionDataPlane.create(..., background, store, response_format)`:**
   - Rejects synchronous calls (`background=False`) with `ValueError`.
   - Returns `InteractionRun(status="in_progress")` immediately; only persists the run for `get(run_id)` lookup when `store=True`.
2. **Reason-Act Steps & Safe Extraction (`RunStep`, `extract_final_answer`):**
   - Steps carry `type` in `{"model_output", "function_call", "function_result"}`.
   - Because runs may terminate with an empty `model_output` step, `extract_final_answer(steps)` iterates `reversed(steps)` and returns the first non-empty `model_output` text.
3. **Stream-First + Poll-Fallback (`stream`, `consume_stream_with_poll_fallback`):**
   - Emits `created`, per-step `start`/`delta`/`stop`, and `completed` (which attaches `UsageMetrics(input_tokens, output_tokens, thought_tokens)`).
   - If the stream drops mid-run (`ConnectionError`), server-side work finishes independently and the client polls `get(run_id)` until `status == "completed"` (`polled.usage` remains `None`).
4. **Structured Output (`DeclineReport`, `parse_typed_output`):**
   - When `response_format=DeclineReport`, raw extracted JSON is parsed into typed `DeclineReport` and `SkuDecline` dataclasses.

## 5. Gherkin Scenarios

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
