# Spans, Traces, and Sessions

Recorded behavior splits into three nested levels deciding what evaluations can measure:

| Unit | Scope | Contents | When to Evaluate |
|---|---|---|---|
| **Span** | Single timed operation | One `model_call` or `tool_call` latency & payload | Granular latency / step profiling |
| **Trace** | One agent invocation (single turn) | Immutable ordered spans: model inputs, tool calls, response | **Single-turn path** checks (e.g., right tool selected) |
| **Session** | Whole multi-turn conversation | Ordered sequence of Traces (`Turn 1 -> Turn 2 -> ...`) | **Cross-turn emergent** checks (context retention, error recovery) |
