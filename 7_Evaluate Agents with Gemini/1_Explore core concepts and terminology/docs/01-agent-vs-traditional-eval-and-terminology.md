# Agent vs. Traditional Evaluation & Core Terminology

## 1. Traditional Model Eval vs. Agent Evaluation
- **Traditional model eval**: Grades a single response (`one prompt -> one answer`).
- **Agent evaluation**: Grades multi-step, tool-using behavior across turns—evaluating tool selection, parameter passing, and conversation flow alongside final text.
- **Why path matters**: A fluent final answer can mask a wrong tool call, bad parameter, or multi-turn goal drift; Gemini evaluates immutable recorded behavior, not just the last string.
- **Course running example**: A day-zero **Google Cloud Support triage agent** starting with zero eval cases, test data, or production traces.

## 2. Gemini Agent Evaluation Glossary
- **Runtime units**:
  - `Deployed agent`: An ADK agent hosted on Gemini platform agent runtime.
  - `Trace`: An immutable record of one agent invocation (single turn), capturing inputs, tool calls, and responses in order.
  - `Session`: A multi-turn user–agent conversation grouping multiple traces.
- **Evaluation primitives**:
  - `Eval case`: A test case with a starting prompt, reference answer, and expected tool calls.
  - `Metric`: A rule scoring one single-turn or multi-turn behavior; **must be defined before any experiment, online monitor, or analysis runs**.
  - `Evaluation suite`: Toolset measuring agent performance across tasks.
- **Workflow & monitoring**:
  - `Experiment`: An offline evaluation run and its report on the Experiments tab.
  - `Online monitor`: A scheduled job scoring a sample of live production traffic.
  - `Issue cluster`: Failures grouped by recurring root cause for batch fixing instead of one-off triage.
  - `Quality Flywheel`: The iterative *Evaluate -> Analyze -> Optimize* cycle.
