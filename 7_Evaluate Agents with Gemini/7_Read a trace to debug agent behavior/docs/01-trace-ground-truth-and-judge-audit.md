# Traces as Ground Truth & Judge Auditing

- **Authoritative evidence**: A trace captures exact model inputs, ordered tool calls + arguments, and responses—showing **what the agent actually did**, not what it should have done.
- **Scores vs. evidence**: Metric scores and rationales are summaries; the underlying trace (`Traces` tab or multi-turn `Session view`) confirms whether a low score indicates a **real behavior defect** or a **noisy judge**.
- **Step-by-step replay**: Inspect each turn sequentially to verify prompt context, tool selection, parameter values, and emitted text.
