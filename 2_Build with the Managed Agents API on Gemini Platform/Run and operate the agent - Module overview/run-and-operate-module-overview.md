# Run and Operate the Agent — Module Overview

## Purpose of This Document

Defining an agent on the Control Plane (Lessons 1–4) only prepares the blueprint—no business task is actually solved until you run the agent on the **Data Plane**, recover cleanly from network drops, carry conversation and sandbox state across turns, and lock down production boundaries.

**The purpose of this document** is to give you a clear mental map of the second half of Module 2 (*Run and Operate the Agent*): why it shifts from Control Plane assembly to Data Plane execution, what four operational capabilities it covers, and how each objective connects directly to the hands-on lessons in this module.

### What This Document Covers
1. **The Shift from Control Plane to Data Plane**: How an assembled agent transitions into live execution inside the managed sandbox.
2. **The Four Operational Objectives**: Background runs, typed results, multi-turn state & blueprints, and production security & ops.
3. **Module Roadmap & Lesson Connections**: Links to [`specs/module-roadmap.md`](specs/module-roadmap.md) and the runnable guides in Lessons 5–7.
4. **Local Verification**: Clarifying that this overview has no standalone code suite, plus where to verify each phase locally.
5. **Applying These Principles From Scratch in Any New Project**: A concise operational sequence for running and hardening any managed agent.

---

## 1. Moving from Control Plane to Data Plane

```mermaid
flowchart LR
    CP["Assembled Agent (Control Plane)"] --> L5["5. Execute agent & handle results (Background runs, streaming steps, typed outputs)"]
    L5 --> L6["6. State across turns & blueprints (Multi-turn persistence, reusable blueprints)"]
    L6 --> L7["7. Secure & harden for production (Operational & security hardening)"]
```

In Lessons 1–4, you established the **Control Plane**: choosing an infrastructure-first sandbox, defining `id`, `system_instruction`, and `base_environment`, mounting GCS data/skills, and registering built-in, MCP, and local tools. This overview frames the **Data Plane** phase—running that assembled agent reliably in the real world.

---

## 2. The Four Module Objectives

1. **Background Runs & Step Streams:**
   Execute agent runs asynchronously (`background=True`, `store=True`), follow the step-by-step reason-act stream (`created` → `start`/`delta`/`stop` → `completed`), and fall back to polling `run.id` if a stream drops.
   → Implemented in [Execute the agent and handle results](../5_Execute%20the%20agent%20and%20handle%20results/execute-agent-and-handle-results.md).
2. **Typed Results (`response_format`):**
   Constrain interactions to structured schemas (like `DeclineReport`) instead of fragile free-form text, and extract answers safely by reverse-scanning `run.steps` past trailing empty `model_output` steps.
   → Implemented in [Execute the agent and handle results](../5_Execute%20the%20agent%20and%20handle%20results/execute-agent-and-handle-results.md).
3. **State Across Turns & Reusable Blueprints:**
   Persist both conversation dialogue (`previous_interaction_id`) and sandbox files (`environment=env_id`) across turns, understand the three nested scopes (`Environment` → `Interaction` → `Iteration`), and derive specialized agent blueprints from a single codebase by varying only `sources` and `tools`.
   → Implemented in [State across turns and blueprints](../6_State%20across%20turns%20and%20blueprints/state-across-turns-and-blueprints.md).
4. **Production Security & Ops:**
   Enforce zero standing project access and per-source tokens, harden `base_environment` safely via REST `PATCH` (resending `sources` and accounting for release allowlist constraints), stay within platform limits, and capture `usage` + tool-observation audit logs.
   → Implemented in [Secure and harden for production](../7_Secure%20and%20harden%20for%20production/secure-and-harden-for-production.md).

---

## 3. End-to-End Walkthrough & Local Verification

- **Roadmap Spec:** [`specs/module-roadmap.md`](specs/module-roadmap.md) documents the transition from Control Plane assembly through Lessons 5, 6, and 7.
- **Local Verification:** This overview folder contains no standalone Python code or `tests/` suite. To verify these four operational pillars offline, run `python -m unittest discover -s tests -v` inside each of Lessons 5, 6, and 7.

---

## 4. Applying These Principles From Scratch in Any New Project

When moving any assembled agent from prototype to production operations, follow this four-stage progression:

1. **Make execution async and recoverable first:** Require `background=True` and `store=True`, consume SSE streams for real-time progress and `usage` (`thought_tokens`), and fall back to polling `run.id` on connection drops.
2. **Enforce structured output contracts early:** Pass typed `response_format` schemas for downstream consumers and always reverse-scan steps for non-empty `model_output`.
3. **Separate multi-turn handles & reuse one codebase:** Persist `(previous_interaction_id, env_id)` together per session, and generate agent variants via declarative `sources` + `tools` configurations rather than duplicating repositories.
4. **Harden and audit before opening traffic:** Restrict data access via per-source tokens, wrap `PATCH` updates so existing `sources` are preserved, check `.result()` on all LROs, and log tool observations + token usage per run.
