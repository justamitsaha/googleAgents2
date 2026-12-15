# Streaming, Typed Outputs & Usage Tracking

## Real-Time Streaming (SSE) & Resilience
- Streaming pushes Server-Sent Events (SSE):
  1. `created` (carries `run.id`)
  2. Per-step: `start` → `delta` (content chunks) → `stop`
  3. `completed` (closes the stream)
- A single event-consumer function handles all event types.
- **Connection drop resilience**: Work runs server-side and continues if the client disconnects. Production pattern: **stream first, fall back to polling by `run.id` (or reconnecting) if dropped** (requires `store=True`).

## Machine-Readable Output (`response_format`)
- Pass a typed schema (`response_format=DeclineReport`) to constrain the final answer to valid structured fields instead of prose:

```python
client.interactions.create(
    agent=AGENT,
    input=task,
    background=True,
    store=True,
    response_format=DeclineReport,
)
```

## Tracking Token Usage (Gotcha)
- `usage` (`input_tokens`, `output_tokens`, `thought_tokens`) is attached to the **streaming `completed` event**, **not** the polled run object.
- Capture `usage` from the stream; monitor `thought_tokens` as a direct cost signal for reasoning-heavy runs.
