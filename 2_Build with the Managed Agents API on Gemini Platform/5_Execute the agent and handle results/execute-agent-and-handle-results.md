# Executing the Agent and Handling Results

## Purpose of This Document

Because a managed agent executes a multi-step reason-act loop—invoking tools, reading sandbox files, and reasoning across turns—an interaction can take seconds or minutes to finish. Treating it like a synchronous request/response API leads to client timeouts, lost work on network blips, fragile text parsing, and missed token-cost telemetry.

**The purpose of this document** is to explain *why* Managed Agent runs must execute asynchronously (`background=True`), *how* `store=True` and SSE streaming combine into a drop-resilient **stream-first, poll-fallback** pattern, how to avoid two common runtime gotchas (trailing empty `model_output` steps and `usage` appearing only on streaming `completed` events), and how `response_format` enforces structured outputs—all demonstrated offline in this folder.

### What This Document Covers
1. **Mandatory Background Execution (`background=True`, `store=True`)**: Why synchronous calls are rejected and how server-side storage enables recovery and multi-turn chaining.
2. **Reason-Act Steps & Safe Answer Extraction**: Understanding `model_output`, `function_call`, and `function_result`, and why you must scan `reversed(run.steps)`.
3. **SSE Streaming, Connection-Drop Resilience & Token Usage**: Stream-first + poll-fallback architecture and why `thought_tokens` appear only on the stream's `completed` event.
4. **Machine-Readable Outputs (`response_format`)**: Constraining answers to a typed schema (`DeclineReport`).
5. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`execution_runtime.py`](execution_runtime.py), [`cymbal_execution_demo.py`](cymbal_execution_demo.py), and [`tests/test_execution_and_results.py`](tests/test_execution_and_results.py).
6. **Local Verification**: Running the offline tests and stream/fallback demo.
7. **Applying These Principles From Scratch in Any New Project**: A practical checklist for resilient async agent clients.

---

## 1. Mandatory Background Execution & Stored Runs

Agent runs execute asynchronously on the platform; **synchronous calls (`background=False`) are rejected** so clients do not block or time out mid-reasoning.

```python
run = client.interactions.create(agent=AGENT, input=task, background=True, store=True)
run_id = run.id
```

- **`background=True`:** `create(...)` returns immediately with `status="in_progress"` and a `run.id` handle. You either stream events from that run or poll until `status="completed"`.
- **`store=True`:** Saves the run server-side so it remains retrievable by `run.id` (essential for polling after a connection drop and for chaining into multi-turn follow-ups). Without `store=True`, polling by `run.id` fails because the server does not retain the run.

---

## 2. Reason-Act Steps & The Empty-Step Extraction Gotcha

A stored run records an ordered list of steps representing the agent's *think → act → observe* loop:
- **`model_output`:** Model reasoning, intermediate plan, or final answer.
- **`function_call`:** The tool name and arguments selected by the model.
- **`function_result`:** The tool execution output returned by the platform into the model's context.

### Gotcha: Trailing Empty `model_output` Step
A completed run can end with an **empty** `model_output` step. If your code blindly reads `run.steps[-1]`, it will extract an empty string or crash. Always scan **backward** until you find the last `model_output` step containing non-empty text:

```python
for step in reversed(run.steps):
    if step.type == "model_output" and step.content and step.content[0].text:
        answer = step.content[0].text
        break
```

---

## 3. Streaming (SSE), Drop Resilience & Token Usage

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

### Real-Time SSE Lifecycle
Streaming pushes Server-Sent Events (SSE) through one uniform event-consumer loop:
1. **`created`** — carries the new `run.id`.
2. **Per-step sequence:** `start` → `delta` (incremental content chunks) → `stop`.
3. **`completed`** — signals the end of the run and closes the stream.

### Connection-Drop Resilience ("Stream First, Poll on Drop")
Because the agent executes **server-side**, a dropped client network connection does *not* cancel the run—work continues on the platform until completion. The production-safe client pattern is:
1. Create the run with `background=True` and `store=True`.
2. Stream SSE events for real-time progress.
3. If the stream disconnects mid-run, fall back to polling `client.interactions.get(run.id)` until `status == "completed"`.

### Gotcha: Where Token `usage` Lives
Token accounting (`input_tokens`, `output_tokens`, and **`thought_tokens`**) is attached to the **streaming `completed` event**—**not** on the polled run object returned by `get(run.id)`.
- Always capture `usage` from the `completed` SSE event when streaming succeeds.
- Monitor **`thought_tokens`** specifically: reasoning-heavy agents can spend far more tokens thinking than emitting final output, making `thought_tokens` a direct cost signal.

---

## 4. Machine-Readable Output (`response_format`)

When an application or downstream workflow consumes an agent's output, free-form prose requires brittle regex or LLM post-processing. Passing `response_format=DeclineReport` constrains the final answer to valid structured fields that deserialize directly into typed objects:

```python
client.interactions.create(
    agent=AGENT,
    input=task,
    background=True,
    store=True,
    response_format=DeclineReport,
)
```

---

## 5. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the full async execution lifecycle offline:

1. **Execution Runtime ([`execution_runtime.py`](execution_runtime.py)):**
   - `ExecutionDataPlane.create()` rejects `background=False` with `ValueError`, stores runs only when `store=True`, and supports `response_format=DeclineReport`.
   - `extract_final_answer()` scans `reversed(steps)` so trailing empty `model_output` steps are safely skipped.
   - `ExecutionDataPlane.stream()` emits `created`, `start`/`delta`/`stop`, and `completed` (with `UsageMetrics` including `thought_tokens`), and supports `drop_after_events` to simulate mid-stream disconnections while server-side execution still completes.
   - `consume_stream_with_poll_fallback()` implements the stream-first + poll-fallback pattern and leaves `polled.usage` as `None` to mirror the platform behavior.
2. **Cymbal Retail Demo ([`cymbal_execution_demo.py`](cymbal_execution_demo.py)):**
   - `cymbal_step_producer()` simulates a 3-iteration reason-act loop (`filesystem_read` → `inventory_mcp` → final JSON `DeclineReport`) followed by a trailing empty `RunStep(type="model_output", content=())`, with `thought_tokens=890`.
   - Runs both an uninterrupted stream (capturing `thought_tokens`) and a dropped stream (`drop_after_events=4`) recovering the typed `DeclineReport` via `get(run.id)`.
3. **1-to-1 Gherkin Verification ([`tests/test_execution_and_results.py`](tests/test_execution_and_results.py) & [`specs/execute-and-results.md`](specs/execute-and-results.md)):**
   - Verifies synchronous rejection, reverse-scan empty-step skipping, SSE event ordering + `thought_tokens` capture, dropped-stream poll fallback (`usage` absent on polled run), typed `DeclineReport` parsing, and `KeyError` when polling unstored (`store=False`) runs.

---

## 6. Local Verification

From this lesson directory, run the offline test suite and execution demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the streaming + drop-fallback demo:** `python cymbal_execution_demo.py`

---

## 7. Applying These Principles From Scratch in Any New Project

When writing a client or backend wrapper around async agent runs in a brand-new project:

1. **Enforce `background=True` and `store=True` by default:** Never rely on blocking calls for multi-step agents, and always persist runs if clients need recovery or multi-turn continuity.
2. **Build one stream-first, poll-fallback wrapper:** Treat SSE disconnects as normal network events—catch stream errors and poll `get(run.id)` until `completed`.
3. **Extract answers by scanning `reversed(steps)`:** Never index `steps[-1]` directly; always guard against trailing empty `model_output` steps.
4. **Log `usage` (especially `thought_tokens`) on the `completed` stream event:** Capture cost telemetry right inside your stream event handler, because polled runs won't carry it.
5. **Pass `response_format` for programmatic consumers:** Define typed schemas (dataclasses or Pydantic models) for any agent output consumed by code, and test both uninterrupted streaming and mid-stream drops offline with simulated producers.
