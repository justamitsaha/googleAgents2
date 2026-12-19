# Designing Tools for Hill Climbing

> **Module:** 9 — Hill Climb Generative and Agentic Systems (`Discovering hill climbing tools and skills`)
> **Lesson:** 11 — Designing tools for hill climbing

## Purpose of This Document

Tools give agents real-world reach—searching, querying, sending, and mutating external state—but every tool added to an agent's prompt also introduces new surfaces for failure. Because models receive tool names, docstrings, and parameter schemas in every prompt, poorly bounded or ambiguous tools silently corrupt selection, malformed arguments, and downstream reasoning. This guide explains the **three types of tool errors**, how to design predictable tools using the **D.U.M.B.** framework, how to hill climb selection, calling, and response comprehension separately, and how to isolate complexity when wrapping large enterprise APIs or external tool servers.

---

## What This Document Covers

1. **Understanding Tool Failures & Error Cascades:** **Selection**, **Calling**, **Understanding**, upstream backend drift, and the five-stage trajectory cascade.
2. **The D.U.M.B. Principles (`Descriptive`, `Uniform`, `Minimal`, `Basic`):** Turning ambiguous, multi-purpose functions into predictable single-responsibility tools.
3. **Hill Climbing Tool Selection:** Tool ablation studies, classification metrics, pruning vs. dynamic loading (and context-cache trade-offs), and function-calling mode controls.
4. **Hill Climbing Tool Calling:** Deterministic JSON/regex schema checks vs. logical parameter errors, plus six strategies to eliminate call failures.
5. **Hill Climbing Tool Response Understanding:** Catching reasoning slips on valid outputs and fixing them via payload pruning and few-shot examples.
6. **Enterprise APIs & External Tool Servers:** Layered subagent translation patterns and why unowned external MCP servers make hill climbing brittle.
7. **Bridging to `agents-cli` & Applying From Scratch:** Connecting tool levers to `google-agents-cli-eval` and adopting deterministic tool contracts in new projects.

---

## 1. Understanding Tool Failures and the Five-Stage Cascade

Before you can improve tool reliability through hill climbing, isolate *which* phase of tool use actually broke. Tool failures map cleanly to three diagnostic questions:

| Error Type | Core Diagnostic Question | Typical Trajectory Signal |
| :--- | :--- | :--- |
| **1. Selection** | Did the agent pick the **right tool** for the task? | Agent calls an overlapping/wrong tool, skips a required lookup, or gets confused among similar schemas. |
| **2. Calling** | Did the agent call the tool with parameters matching both the **schema** and **task requirements**? | HTTP 400 validation errors, malformed JSON, wrong types/formats, or syntactically valid but logically wrong arguments. |
| **3. Understanding** | Did the agent correctly **interpret the tool's response** afterward? | Tool returned valid data, yet the next turn ignores fields, hallucinates missing values, or plans as if it failed. |

*(Watch out for a fourth, external complication: **changes in the backend system behind the tool**, such as an unannounced API parameter update. Production failures can appear even when nothing in your agent changed.)*

### How One Tool Error Derails an Entire Trajectory
Because agent frameworks inject tool descriptions into each model prompt and feed every tool result back into the context window, a single tool slip poisons subsequent reasoning across five stages:

1. **Successful start:** The agent begins along a valid plan.
2. **Tool failure:** A tool call fails or returns confusing/unexpected data.
3. **Compromised reasoning:** The next reasoning step treats the bad observation as fact.
4. **Flawed action:** The agent issues an incorrect follow-up call based on corrupted state.
5. **Derailed execution:** Errors compound until the final outcome fails.

For this reason, tool hill climbing always prioritizes optimizing **tool names, descriptions, and schemas** first—the exact surface the model reads on every call—before modifying tool implementation code when needed.

---

## 2. Designing Predictable Tools: The D.U.M.B. Principles

The best defense against tool failures is designing tools a model struggles to misuse. Predictable tools follow the **D.U.M.B.** rubric: **Descriptive, Uniform, Minimal, and Basic**.

| Principle | Meaning | Non-Compliant Anti-Pattern | D.U.M.B. Correction |
| :--- | :--- | :--- | :--- |
| **Descriptive** | Name, docstring, and parameter names clearly state what the tool does, when to use it, and what each argument accepts. | `process_data(a, b)` documented as `"Processes data using inputs a and b."` | Rename to `calculate_aggregate_expenses` with explicit parameters such as `expense_records` and `filter_category`. |
| **Uniform** | Inputs, return payloads, and error structures keep a consistent shape across all scenarios. | `get_user` accepts different arguments and returns incompatible schemas for active vs. inactive users. | Accept a single `user_id` and always return a consistent structure containing an `is_active` flag, handling status logic in backend code. |
| **Minimal** | Expose only essential arguments with narrow, constrained types. | Calendar creation tool exposing 15 arguments (`timezone`, `reminder_offsets`, `colors`, etc.). | Expose 3–4 essential parameters and supply sensible defaults for everything else inside tool code. |
| **Basic** | Strictly single-purpose with zero overlapping functionality—one clear tool per distinct intent. | `manage_user(mode, ...)` overloaded to create, update, delete, and fetch users. | Split into focused single-purpose tools (`create_user`, `delete_user`, etc.). |

Whenever a trajectory reveals recurring tool errors, audit the offending tool against **D.U.M.B.**—vague descriptions, inconsistent return shapes, argument bloat, or overlapping tools account for most tool-layer defects.

---

## 3. Hill Climbing Each Tool Error Type

### A. Hill Climbing Tool Selection
Selection accuracy drops sharply once too many tools compete inside the context window—schemas crowd tokens and blur boundaries between similar functions.

1. **Run a Tool Ablation Study:** Remove candidate tools from the agent (along with evaluation cases strictly dependent on those removed tools) and re-measure selection accuracy on the remaining set.
   - If accuracy rises after removing tools, your toolset is **too large**. Consolidate overlapping tools, prune unnecessary ones, or partition the agent into focused subagents that each hold only a small tool subset.
   - Treat selection as a **single- or multi-class classification problem**: label which tool(s) belong to each user intent/task type and inspect per-tool **accuracy, precision, and recall** to pinpoint exact pairs that confuse the model.
2. **Weigh Dynamic Tool Loading Against Context Caching:** Loading only input-relevant tools dynamically reduces clutter, *but* changing the tool list across requests **invalidates prompt prefix caches (context caching)**—which can raise token cost and latency.
3. **Keep Tools `Basic` + Refine Docstrings/Instructions:** Clear boundaries eliminate ambiguity about which tool applies at each step.
4. **Use Function Calling Modes:** Temporarily force at least one tool call, restrict choices to an explicit allowlist, or disable tool calling inside specific sub-steps to prevent unwanted calls in sensitive states.

### B. Hill Climbing Tool Calling
Unlike open-ended prose quality, **tool calling is largely deterministic and binary**: either a generated call satisfies the JSON schema or it fails. You can verify syntax, field names, types, enums, and regex patterns programmatically without an AI judge.

Common failure modes fall into two buckets:
- **Syntactic / Schema Bugs (`JSON format bugs`, `Invalid tool parameters`):** Catchable via HTTP 400 validation errors in traces and direct argument-vs.-schema comparison:
  ```python
  # Malformed: natural language instead of strict typed schema fields
  create_event(when="next friday at 3", invitees="alex, sam", duration="1hr")

  # Valid: strict ISO timestamp, typed list, and integer minutes
  create_event(start="2026-06-12T15:00", attendee_ids=["alex", "sam"], duration_minutes=60)
  ```
- **Logical Parameter Errors (`Incorrect parameter values`):** Valid JSON and valid types, yet wrong values (e.g., swapped start/end IDs)—detected by inspecting pre-call reasoning in traces.

**Six practical fixes for tool calling errors:**
1. **Simplify the parameter schema:** Flatten nested objects and complex arrays into simple strings, enums, or flat lists.
2. **Reinforce formats in descriptions:** State constraints explicitly (e.g., `"format: YYYY-MM-DD"`).
3. **Add few-shot call examples** directly in instructions.
4. **Offload payload construction to code:** Keep LLM-facing arguments minimal and flat; assemble deeply nested enterprise JSON request bodies inside your Python/Go tool implementation.
5. **Enforce strict schema validation:** Enable model-level structured/strict schema adherence where supported to prevent type and format drift.
6. **Clarify logical parameter semantics** in the tool description (explaining *when* and *how* parameters relate, with usage examples).

### C. Hill Climbing Tool Response Understanding
Here the tool executed properly and returned accurate data—yet the next trajectory step **ignores valid fields**, **hallucinates missing numbers**, or **fails to connect the result back to the user's goal**. Inspect the step immediately following the tool return to spot cases where the model acts as though a valid payload failed.

Two high-leverage fixes solve most response-comprehension failures:
1. **Simplify the response payload:** Strip unused metadata, verbose logs, and deep nesting inside tool code so the model receives only compact, uniform fields.
2. **Provide few-shot response examples:** Demonstrate how to read and reason over edge-case or multi-record tool outputs before planning the next turn.

---

## 4. Enterprise APIs and External Tool Server Risks

### The Enterprise API Translation Challenge
Exposing a raw enterprise API (hundreds of endpoints, deep object graphs, sprawling payloads, thousands of documentation pages) directly as agent tools overwhelms single-turn reasoning and causes constant selection and calling errors.

Instead of binding raw APIs directly to the primary agent, introduce a layered translation stack:

```mermaid
flowchart TD
    PA["Primary Agent\n(Orchestrates user goal & delegates subtasks)"] --> SA["Specialized Subagent Layer(s)\n(Scoped domain responsibilities)"]
    SA --> DT["Narrow D.U.M.B. Tools\n(Descriptive, Uniform, Minimal, Basic + safe defaults)"]
    DT --> API["Complex Enterprise API\n(Nested payloads & hundreds of methods isolated in code)"]
```

Three rules make enterprise integrations reliable:
- **Wrap APIs into narrow D.U.M.B. tools** tailored to specific user intents rather than 1:1 raw REST endpoints.
- **Layer specialized subagents** so no single model context holds dozens of unrelated tools.
- **Hardcode safe defaults** and nested payload assembly inside tool code instead of forcing the model to populate optional enterprise boilerplate.

### Risks of External Tool Servers (e.g., MCP)
Connecting to external tool servers via open protocols such as **Model Context Protocol (MCP)** accelerates prototyping by instantly importing capabilities. For serious hill climbing, however, third-party servers you do not own carry major risks:
- **Unannounced drift:** Providers can edit tool descriptions, schemas, or backend semantics silently, breaking your agent without any local code change.
- **No direct optimization control:** You cannot hill climb tool names, docstrings, or payload pruning on a server you do not control.
- **Brittle tuning:** Fitting your agent's prompts around quirks of an unowned external server creates fragile optimization that collapses the moment that server changes.

---

## 5. Bridging Tool Design to `agents-cli` (`google-agents-cli-eval`)

The `agents-cli` hill climbing guidance (`google-agents-cli-eval/references/hillclimb.md`) reinforces these exact tool-layer mechanics:
- **Trimming `Tool count` and `Tool output size`:** Because every attached tool schema travels with every model call, pruning unused tools and trimming tool return payloads directly improves **both** selection accuracy and token/latency cost.
- **Merging paired tools:** Inspecting `eval_cases[].agent_data` trajectories reveals tools the agent always invokes back-to-back—merging them cuts turns and latency simultaneously.
- **Protecting prompt prefix `Caching`:** Keep the exposed tool roster stable across turns whenever possible rather than mutating tool lists mid-session so prefix caches stay warm.
- **Isolating root causes on `train`:** Separate HTTP/schema call defects from reasoning misinterpretations in `train` traces while keeping `holdout` isolated to summary scores.

---

## 6. Applying These Principles From Scratch in Any New Project

Adopt these habits when designing tools for any new agentic system:

1. **Specify Tool Contracts Before Writing Wrappers (SDD & Gherkin):**
   - Capture every external action as a Gherkin `Given / When / Then` scenario defining minimal inputs, uniform outputs, and failure structures before coding API wrappers.
2. **Audit Every New Tool Against D.U.M.B.:**
   - Reject `manage_*` God-tools, multi-mode payloads, or 10+ argument wrappers during code review; keep nested JSON assembly and enterprise defaults strictly inside deterministic wrapper functions.
3. **Write Offline Deterministic Unit Tests for Tool Schemas & Trimming:**
   - Test JSON schema conformance, regex/format validators, payload pruning, default injection, and mock error responses offline with `unittest`/`pytest` before running LLM evaluations.
4. **Budget Tool Count Per Agent & Benchmark Cache Impact:**
   - Cap each agent/subagent to its minimal required toolset, verify selection precision/recall via small ablation checks when accuracy drops, and verify prefix caching isn't broken by unnecessary dynamic tool swapping.
5. **Wrap Uncontrolled External MCP Servers Behind Owned Adapters:**
   - Whenever production reliability matters, wrap unstable third-party tool servers behind version-pinned, D.U.M.B.-compliant local adapters whose descriptions, defaults, and return payloads you control and can safely hill climb.
