# Gemini Four Pillars & Why Sandboxes Exist

## Why Untrusted Code Needs Isolation
- Language models hit limits on exact math, complex logic, and dynamic data manipulation; enterprise agents must synthesize and run code on the fly.
- Generated code is shaped by user inputs and external data, making it **untrusted** — running it inside trusted production orchestration is a security risk.
- Solution: Separate **trusted Agent Runtime** orchestration from **isolated, ephemeral Agent Sandboxes**.

## Gemini Platform's Four Pillars (April 2026)

| Pillar | Purpose | Key Components |
|---|---|---|
| **Build** | Author & orchestrate agents | Agent Studio (low-code), ADK (code-first), Sub-agents, Model Garden templates, Batch/event-driven support |
| **Scale** | Run production workloads | Agent Runtime, Agent Memory Bank (vector cross-session recall), Agent Sessions (turn state), Agent Sandbox |
| **Govern** | Security & compliance | Agent Identity, Agent Registry, Agent Gateway, Anomaly Detection, Threat Detection, Security Dashboard |
| **Optimize** | Test & improve quality | Agent Simulation, Agent Evaluation, Observability, Agent Optimizer |
