# Restructuring System Architecture

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Implementing redesign`)
> **Lesson:** 17 — Restructuring system architecture

## Purpose of This Document

When evaluation scores plateau, teams reflexively double down on prompts, model upgrades, or tool docstrings—treating every symptom as an agent defect. Yet generative agents never run in a vacuum: they execute inside a framework runtime, query databases, and rely on external tool servers. This guide explains **why** underlying infrastructure bottlenecks quietly cap agent quality, cost, and latency, **how** to diagnose **framework limitations**, **database reliability**, and **Model Context Protocol (MCP) vs. direct tool** trade-offs, and **when** to stop tuning the agent and re-architect the surrounding system instead.

---

## What This Document Covers

1. **System Dependencies Beyond the Agent:** Why no amount of prompt or docstring tuning fixes a bottleneck located outside the agent boundary.
2. **Three Core Architectural Bottlenecks:** Auditing **Framework limitations**, **Database reliability**, and **MCP vs. direct tool implementations**.
3. **Diagnostic Decision Flow:** Distinguishing internal reasoning/prompt defects from external system constraints before burning additional hill-climbing rounds.
4. **Bridging to `agents-cli` & ADK 2.0:** Separating `Harness or infra errors` during stall triage and structuring owned tool wrappers (`tools.py` / `tools.go`) alongside `Workflow` boundaries.
5. **Applying These Principles From Scratch in Any New Project:** Designing clean dependency boundaries, health metrics, and offline failure-simulation tests upfront.

---

## 1. Looking Outside the Agent: System Dependencies

It is easy to treat agent performance as if everything happens inside model weights, instructions, and tool schemas. In reality, **underlying system architecture sets hard ceilings on your agent's metrics**:

- Unreliable external services trigger cascading trajectory errors even when the agent picks the right tool with valid arguments.
- Rigid runtime orchestration constrains concurrency, state management, or retries.
- High-latency data stores inflate end-to-end response times regardless of how lean your prompts are.

**Core rule:** **When the bottleneck is external, the redesign must happen outside the agent.** Recognizing when to shift from *tuning the agent* to *restructuring system architecture* prevents weeks of futile prompt edits.

```mermaid
flowchart TD
    Stall["Agent Metrics Plateau or Fail\n(Quality, Latency, or Reliability)"] --> Check{"Where Do Trajectories\n& Traces Point?"}
    Check -->|"Model reasoning / prompt ambiguity /\nwrong tool selection"| In["Tune Inside the Agent\n(Model, Prompt, Tool Schemas, Workflow)"]
    Check -->|"Orchestrator ceilings, DB timeouts,\nstale data, or 3rd-party MCP instability"| Out["Restructure System Architecture\nOutside the Agent"]
    Out --> F1["Framework Limitations\nRe-evaluate or replace limiting runtime constraints"]
    Out --> F2["Database Reliability\nHarden data stores, indexes, SLAs & error handling"]
    Out --> F3["MCP vs. Direct Tools\nReplace unstable 3rd-party MCP with owned direct tools"]
```

---

## 2. Three Architectural Surfaces to Audit

When trajectory diagnosis (`Diagnosing issues with trajectories`) reveals repeated failures or latency spikes that internal prompt/tool tweaks fail to budge, evaluate these three underlying dependencies:

| Architectural Surface | Diagnostic Questions to Ask | Structural Fix |
| :--- | :--- | :--- |
| **Framework limitations** | Does the framework's runtime model (hidden compaction, concurrency limits, rigid step abstractions, or start-up overhead) block the call patterns and state control your agent requires? | Reconfigure framework defaults explicitly, bypass limiting abstractions with custom orchestration, or migrate to a framework suited to your graph/control needs. |
| **Database reliability** | Are slow queries, connection timeouts, transient failures, or stale/unindexed records causing valid tool calls to fail or return corrupted observations? | Harden the database and data pipeline itself—indexing, caching, schema integrity, retry/backoff, and service reliability—rather than asking prompts to "work around" flaky data. |
| **Model Context Protocol (MCP) vs. direct tools** | Is a third-party MCP server introducing unexplained latency, shifting tool descriptions, inconsistent payloads, or downtime outside your team's control? | Replace unstable third-party MCP tool servers with **direct, owned tool implementations** so you gain deterministic contracts, full payload pruning, and true hill-climbing control. |

### Why Direct Tools Beat Unowned MCP Servers in Critical Flows
Connecting external MCP servers speeds up initial prototyping by importing capabilities immediately. However, as established in the tool design lesson (`Designing tools for hill climbing`), you **cannot hill climb tools hosted on a third-party server you do not control**—and third-party changes can break your tuned agent silently. When an MCP dependency becomes a reliability or optimization bottleneck, replacing it with an owned direct tool restores stability and allows full D.U.M.B. tuning (`Descriptive`, `Uniform`, `Minimal`, `Basic`).

---

## 3. Bridging System Architecture to `agents-cli` & ADK 2.0

The `agents-cli` workflow and ADK 2.0 structure directly reinforce keeping agent logic decoupled from surrounding infrastructure:

- **Catching infrastructure bottlenecks during stall triage (`google-agents-cli-eval`):** In `references/hillclimb.md`, when 2–3 rounds yield no improvement, you explicitly stop editing the agent and separate **Agent bugs** from **Harness or infra errors**—such as API timeouts, quota throttling, failed runtime sessions, or dropped evaluation cases flagged by `Inference summary: N/M succeeded`.
- **Measuring true runtime latency vs. framework startup:** Local CLI evaluation runs can mix framework startup latency with actual request latency; `hillclimb.md` recommends timing already-running instances or measuring deployed dev environments (`google-agents-cli-observability`) so framework bootstrap time isn't confused with model/tool performance.
- **Direct owned tools & clean error returns (`google-agents-cli-adk-code`):** ADK separates agent orchestration (`agent.py` / `agent.go`) from direct tool implementations (`tools.py` / `tools.go` and domain modules). Furthermore, direct tools should return **explainable structured errors** (for example, unreachable source, missing record, invalid input) rather than raising uncaught exceptions that crash the session—preventing transient downstream hiccups from terminating entire runs.

---

## 4. Applying These Principles From Scratch in Any New Project

Design clean system boundaries into a new agent project from day one so external bottlenecks are immediately visible and fixable:

1. **Separate Agent Metrics From Infrastructure Telemetry:**
   - Monitor database latency, upstream API HTTP error rates, and tool execution durations independently from model reasoning quality (`google-agents-cli-observability` / OpenTelemetry spans) so infra degradation is never misdiagnosed as a prompt regression.
2. **Place Owned Direct Tool Boundaries Around External Systems:**
   - Specify data access and external side-effect contracts upfront in Spec-Driven Development (SDD) / Gherkin scenarios (`Given / When / Then`), and implement them in owned, narrow tool modules (`tools.py` / `tools.go`) rather than exposing volatile raw databases or uncontrolled third-party MCP servers on critical paths.
3. **Require Explainable Error Payloads Instead of Crashes:**
   - Ensure every database or API wrapper catches transient timeouts/errors cleanly and returns deterministic, machine-readable error results so the agent and `Workflow` retry boundaries (`RetryConfig`, fallback routes) handle faults gracefully.
4. **Verify Infrastructure Failure Modes Offline Before Live Evals:**
   - Write offline `unittest` suites mocking database timeouts, empty/stale records, and upstream 5xx responses to prove your direct tool adapters and workflow fallbacks behave deterministically without touching live APIs or spending LLM eval tokens.
