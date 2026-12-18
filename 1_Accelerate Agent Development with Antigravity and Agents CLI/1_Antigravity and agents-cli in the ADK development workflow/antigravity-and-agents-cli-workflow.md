# Antigravity and `agents-cli` in the ADK Development Workflow

## Purpose of This Document

Building production AI agents requires **more than calling a language model in a loop**. You need a repeatable way to design deterministic guardrails, keep AI coding assistants aligned with the latest framework APIs, and verify agent behavior before deploying to the cloud.

**The purpose of this document** is to give you a clear, self-contained conceptual foundation for building **ADK 2.0** (Agent Development Kit) agents using **Antigravity** and **`agents-cli`**. Rather than listing isolated commands or jargon, it explains *why* each tool and practice exists, *how* they work together, and *how* those principles map directly to the working **Ambient Expense Approval Agent** inside this lesson folder.

### What This Document Covers
1. **The Shift to Architect-Led "Vibecoding"**: How your role changes from typing boilerplate to defining rules, delegating implementation, and reviewing agent graphs.
2. **Antigravity as an Agentic Workspace**: How Antigravity's surfaces, workspace safeguards, and verifiable artifacts keep AI-assisted development predictable.
3. **Spec-Driven Development (SDD) & Gherkin**: Why writing a technical spec and Given-When-Then scenarios *before* generating code prevents AI drift and makes code safely regenerable.
4. **Bridging the Domain Knowledge Gap with `agents-cli` & ADK 2.0**: Why coding agents fall back to outdated ADK 1.x patterns out of the box, and how `agents-cli` installs domain skills (`~/.agents/skills/`) to enforce ADK 2.0 graph workflows.
5. **End-to-End Walkthrough of the Reference Example**: How every concept above appears in [`specs/expense-agent.md`](specs/expense-agent.md), [`agent.py`](agent.py), and [`tests/test_expense_agent.py`](tests/test_expense_agent.py).
6. **Applying These Principles in Any New Project From Scratch**: A concrete, reusable checklist for setting up Git, `AGENTS.md`, skills, SDD specs, and offline tests in a brand-new project.

---

## 1. The Shift to Architect-Led "Vibecoding"

In traditional software development, you spend much of your time wiring framework boilerplate—defining classes, connecting graph edges, and writing glue code. With an agentic IDE, the bottleneck shifts from *typing syntax* to *specifying exact behavior*.

In this workflow, **vibecoding** does **not** mean blindly accepting whatever code an AI generates. Instead, it means stepping into the **Architect Role** while the AI assistant handles implementation details. You stay in control through a three-step loop:

1. **Describe (State intent and hard boundaries):**
   You express the agent's purpose, exact thresholds, branch outcomes, and non-LLM boundaries in clear language.
   - *Why precision matters here:* Natural language can hide edge-case bugs. Saying "high expenses need review" leaves the boundary ambiguous; stating "`< $100` auto-approves without an LLM, while `>= $100` requires security screening and human sign-off" removes guesswork.
2. **Delegate (Let the AI write the boilerplate):**
   Antigravity translates your rules into ADK graph edges, LLM node configurations, and human-in-the-loop pauses (`RequestInput`).
3. **Direct (Verify the graph before moving on):**
   Instead of assuming the generated code matches your intent, you ask the agent to walk through the wired graph and inspect the exact conditions. Catching a subtle discrepancy early—such as `> $100` instead of `>= $100`—prevents downstream logic errors from compounding.

---

## 2. Antigravity: Surfaces, Safeguards, and Artifacts

**Antigravity** is an agentic IDE and CLI environment built to collaborate with coding agents safely across multi-step tasks. Understanding its layout and safety boundaries helps you decide *how* to work with it.

### Two Complementary Surfaces
- **Editor View:** Your primary workspace for active development—inline completions, targeted file edits, and step-by-step execution when you are focused on shaping a specific module or test.
- **Manager Surface:** A coordination view for spawning and monitoring multiple agents running tasks asynchronously. For example, one agent can research an API or documentation in the background while you review generated code in the editor.

### Built-in Safeguards
Delegating code generation only works if the agent cannot silently break your machine or hide what it did:
- **Bounded Workspace Access:** File reads, writes, and terminal commands are constrained to the active project workspace. Actions with broader impact—such as global package installs or accessing external credentials—require explicit user permission.
- **Verifiable Artifacts:** Rather than forcing you to read raw tool logs to figure out what happened, Antigravity produces concrete, inspectable deliverables (such as `agent.py`, `pyproject.toml`, `Makefile`, architecture specs, and test summaries).
  - *Best practice:* Reference artifacts by exact name in follow-up prompts (for example, *"Update `agent.py` to match Scenario 3 in `specs/expense-agent.md`"*). This keeps conversation context compact and avoids re-explaining prior decisions.

---

## 3. Spec-Driven Development (SDD)

### Why Write a Spec Before Prompting Code?
When you build a complex agent purely through back-and-forth chat messages, requirements get scattered across the conversation (**context fragmentation**). Eventually, the coding agent forgets earlier rules, edits break working behavior, and you become reluctant to regenerate code because you might lose invisible fixes.

**Spec-Driven Development (SDD)** solves this by making a checked-in markdown specification (here, [`specs/expense-agent.md`](specs/expense-agent.md)) the **single source of truth**:
- **You author the blueprint; Antigravity translates it into code.**
- **Code becomes disposable and regenerable:** Because all rules live in the spec, you can iterate fearlessly or regenerate modules without losing design intent.
- **Zero re-explanation:** Future prompts simply point to the spec file instead of repeating background requirements.

### The Four Essential Parts of an Agent Spec

| Spec Element | What It Contains | Why It Matters |
|---|---|---|
| **1. Background ("Why")** | Business goal and architectural rationale (e.g., why PII scrubbing and `$100` routing run in Python instead of an LLM). | Knowing *why* a rule exists helps the coding agent make sound decisions on downstream steps and edge cases. |
| **2. Visual Architecture** | A Mermaid flowchart showing every node, conditional branch, and pause/end state. | Gives both human reviewers and the coding agent an unambiguous structural map before a single line of Python is written. |
| **3. Pinned Versions** | Explicit dependency versions (e.g., `Python >=3.11`, `google-adk==2.16.0`, `google-agents-cli==1.18.0`). | Prevents the coding agent from falling back to outdated library APIs from its training cutoff. |
| **4. Technical Design & Gherkin Scenarios** | Exact input schemas, node contracts, failure modes, and Given-When-Then acceptance criteria. | Turns vague feature ideas into concrete, testable contracts. |

### Gherkin Scenarios as "Definition of Done"
Gherkin uses a structured **`Feature` → `Scenario` → `Given` (initial state) → `When` (trigger) → `Then` (expected outcome)** format:

```gherkin
Feature: Expense Report Processing

  Scenario: Low-value expense auto-approval
    Given an expense report with amount: 45
    When the agent processes the report
    Then it auto-approves with no LLM call

  Scenario: High-value expense with PII in the description
    Given an expense report with amount: 250 and an SSN in the description
    When the agent processes the report
    Then it redacts the SSN before the LLM reviewer sees it
    And it routes to human approval after the LLM review
```

Notice how readable this is even for non-programmers, yet how directly it maps to automated tests. Each Gherkin scenario becomes both:
1. Your **Definition of Done** when directing Antigravity to build the agent.
2. A **1-to-1 unit test** in [`tests/test_expense_agent.py`](tests/test_expense_agent.py) that proves the code honors the spec.

### Prompting & Reviewing with SDD
With a spec in place, keep chat instructions short and anchored to files—for example:
> *"Review `specs/expense-agent.md` and implement Scenario 2. Confirm changed files."*

Always read the response critically: verify that conditional edges, threshold comparisons, and security checkpoints are wired exactly as drawn in the Mermaid diagram before moving to the next scenario.

---

## 4. Bridging the Domain Knowledge Gap with `agents-cli` & ADK 2.0

### The Problem: Framework Drift in Coding Agents
Even a capable coding agent only knows what was common in its training data. Out of the box, it will often write generic Python scripts or fall back to **legacy ADK 1.x** constructs (such as `SequentialAgent` + `LlmAgent` chains).

For **ambient agents**—agents that react to background events rather than synchronous chat turns—ADK 1.x falls short because it lacks native graph routing and session-based pause/resume primitives. **ADK 2.0** introduces:
- The graph **`Workflow`** API with plain Python function nodes and typed/conditional edges (`START`, `END`).
- **`RequestInput`** for pausing an execution cleanly while waiting for human-in-the-loop (HITL) approval.

### How `agents-cli` and the Skills System Solve It
**`agents-cli`** (`google-agents-cli==1.18.0`) is the lifecycle command-line toolchain for scaffolding, testing, and deploying ADK agents to the Gemini platform. Just as importantly, it distributes up-to-date framework knowledge to your AI coding tools:

1. Running its setup command (`uvx google-agents-cli==1.18.0 setup`, captured in [`Makefile`](Makefile)) installs **7 domain-specific skill files** into `~/.agents/skills/` using the open **`agentskills.io`** standard.
2. Compatible coding agents—including **Antigravity**, **Gemini CLI**, **Claude Code**, **Cursor**, and 40+ other tools—automatically scan and load `~/.agents/skills/` at startup.
3. Among those skills, **`google-agents-cli-adk-code`** supplies current **ADK 2.0** API patterns (`Workflow`, `LlmAgent`, `RequestInput`), keeping generated code on ADK 2.0 throughout the entire build.

### The Complete Development Loop
Putting all four concepts together gives you a repeatable workflow:

```text
Spec + Gherkin (You)
        │
        ▼
Antigravity + Auto-Loaded ADK 2.0 Skills (from agents-cli)
        │
        ▼
ADK 2.0 Code, Configs & Tests (Artifacts)
        │
        ▼
Developer Review & Direction (Catch edge bugs early, iterate via spec)
```

---

## 5. Reference Example Walkthrough: The Ambient Expense Agent

This folder includes a complete, runnable implementation of an **Ambient Expense Approval Agent** that demonstrates how deterministic Python, an LLM reviewer, and human sign-off work together inside an ADK 2.0 graph.

### Why a Hybrid Architecture?
Unlike a chatbot, an ambient expense agent processes incoming JSON events (`amount`, `submitter`, `category`, `description`, `date`). A common mistake is sending *every* event straight to an LLM. Instead, [`specs/expense-agent.md`](specs/expense-agent.md) and [`agent.py`](agent.py) intentionally restrict the LLM to the one task it is best at—qualitative risk assessment—while keeping rules and security deterministic:

```mermaid
flowchart TD
    START(["START (Expense JSON)"]) --> R["route_by_amount (Python)"]
    R -->|"< $100"| AUTO["auto_approve (No LLM)"] --> END_NODE(["END"])
    R -->|">= $100"| SEC["security_checkpoint (Python: Redact PII + Injection Check)"]
    SEC -->|"Prompt injection detected"| HITL["human_review (RequestInput HITL)"]
    SEC -->|"Clean (PII scrubbed)"| LLM["risk_reviewer (LlmAgent)"]
    LLM --> HITL
    HITL --> FIN["finalize_decision (Python)"] --> END_NODE
```

### How Each Node Works in [`agent.py`](agent.py)
1. **Deterministic Cost & Boundary Guard (`route_by_amount` & `auto_approve`):**
   - Validates `amount >= 0`.
   - Any expense strictly under `$100` (`APPROVAL_THRESHOLD_USD = 100.0`) routes to `auto_approve` and finishes immediately with `llm_called: False`.
   - *Concept taught:* Never pay LLM latency, token cost, or non-determinism for a simple numeric rule.
2. **Pre-LLM Security Boundary (`security_checkpoint`):**
   - Runs **before** any data reaches the model on `>= $100` expenses.
   - `scrub_pii()` replaces SSNs with `[REDACTED_SSN]` and credit-card numbers with `[REDACTED_CC]` so sensitive data never leaves the trusted Python boundary.
   - `detect_prompt_injection()` scans for adversarial phrases (such as *"ignore previous instructions"*, *"bypass review"*, or *"auto-approve"*). If detected, `route_after_security()` bypasses the LLM completely and escalates straight to human review with a security alert.
3. **Scoped LLM Judgment (`build_risk_reviewer`):**
   - Uses an ADK `LlmAgent` (`risk_reviewer`) that receives **only** the scrubbed payload.
   - Assesses business risk (`LOW`, `MEDIUM`, or `HIGH`) with a short rationale, without authority to make the final approval decision.
4. **Human-in-the-Loop Pause (`request_human_approval` & `finalize_decision`):**
   - Yields ADK 2.0 `RequestInput` to pause the workflow until a manager replies `"approve"` or `"reject"`, then normalizes the response into `"APPROVED"` or `"REJECTED"`.
5. **Offline-First Verification (`process_expense_local`):**
   - [`agent.py`](agent.py) guards its `google.adk` imports with `HAS_ADK` and provides `process_expense_local()` so the exact workflow state machine can be tested locally with a stubbed `llm_reviewer_fn`—no cloud credentials or live API calls required.

### Lesson Files at a Glance

| File | Role in the Workflow |
|---|---|
| [`specs/expense-agent.md`](specs/expense-agent.md) | SDD blueprint: background rationale, Mermaid graph, pinned versions (`google-adk==2.16.0`, `google-agents-cli==1.18.0`), node rules, and 5 Gherkin scenarios. |
| [`agent.py`](agent.py) | ADK 2.0 `Workflow` wiring (`build_expense_workflow`), deterministic guardrails (`route_by_amount`, `security_checkpoint`), HITL node (`request_human_approval`), and offline runner (`process_expense_local`). |
| [`tests/test_expense_agent.py`](tests/test_expense_agent.py) | `unittest` suite mapped 1-to-1 to the 5 Gherkin scenarios (low-value auto-approve, `$100` boundary, SSN redaction, credit-card redaction, and prompt-injection bypass). |
| [`pyproject.toml`](pyproject.toml) | Project metadata and pinned `google-adk==2.16.0` / `google-agents-cli==1.18.0` dependencies. |
| [`Makefile`](Makefile) | Convenience targets: `setup-skills` (`uvx google-agents-cli==1.18.0 setup`), `install`, `test`, and `demo`. |

### Verifying the Example Locally
From this lesson directory, you can run the unit tests and local demo script offline using standard Python:
- Run all 5 Gherkin-mapped scenario tests: `python -m unittest discover -s tests -v`
- Run the sample local scenarios (under `$100`, SSN redaction, and prompt injection): `python agent.py`

---

## 6. Applying These Principles in Any New Project From Scratch

You do not need this course repository to use this workflow. Whenever you start a brand-new generic project (an ADK agent, a backend service, or an automation pipeline), follow this six-step setup so your AI coding assistant works from clear specifications instead of guesswork:

1. **Establish the Repository Boundary (`git init` + `.gitignore`):**
   Initialize Git at your project root and add a `.gitignore` for caches, virtual environments, and `.env` secrets. Antigravity walks upward to the Git root to discover project rules and skills, and clean diffs make reviewing delegated code edits effortless.
2. **Load Up-to-Date Domain Knowledge (`agents-cli` & Skills):**
   - For ADK / Gemini projects, ensure the `google-agents-cli` skills are installed in `~/.agents/skills/` (`uvx google-agents-cli==1.18.0 setup`).
   - For project-specific workflows or internal conventions, add custom `SKILL.md` files under `.agents/skills/<skill-name>/SKILL.md` inside your repo so every contributor (and agent) shares the same runbooks.
3. **Create a Root `AGENTS.md` (Your Project Constitution):**
   Write a short `AGENTS.md` at the repo root defining your team's non-negotiables: coding standards, where deterministic logic must stay outside the LLM, how tests must run offline, and which frameworks/versions are allowed.
4. **Pin Runtime & Dependencies Upfront:**
   Create `pyproject.toml` (or your stack's lockfile/manifest) with explicit versions (e.g., `requires-python = ">=3.11"`, `google-adk==2.16.0`) *before* prompting for implementation so the AI never falls back to deprecated APIs.
5. **Write `specs/<feature>.md` Before Generating Code:**
   Author one spec per major feature containing the **4 SDD pillars**:
   - **Background ("Why")** — business intent and why deterministic/security boundaries exist.
   - **Visual Architecture** — a Mermaid flowchart of nodes, branches, and HITL pauses.
   - **Pinned Versions** — exact framework versions used by the feature.
   - **Technical Design + Gherkin Scenarios** — input/output schemas and `Given / When / Then` scenarios serving as your Definition of Done.
6. **Build in Short `Describe → Delegate → Direct` Iterations:**
   - Prompt the agent against one scenario at a time (e.g., *"Review `specs/<feature>.md` and implement Scenario 1 with matching unit tests."*).
   - Map automated tests (`tests/test_<feature>.py`) 1-to-1 to your Gherkin scenarios using mocks/stubs for external LLMs or APIs so verification runs in milliseconds offline.
   - Inspect every conditional boundary (`<` vs `<=`, `>=` vs `>`) and security gate before moving to the next scenario—keeping your spec as the durable source of truth and your code safely regenerable.
