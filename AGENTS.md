# Workspace Agent Guide (`googleAgents2`)

## Purpose
This repository refines an AI agent development curriculum so that every lesson is **self-explanatory and concept-driven** rather than a terse list of commands. It applies the workflow principles taught in Module 1, Lesson 1 ([`antigravity-and-agents-cli-workflow.md`](1_Accelerate%20Agent%20Development%20with%20Antigravity%20and%20Agents%20CLI/1_Antigravity%20and%20agents-cli%20in%20the%20ADK%20development%20workflow/antigravity-and-agents-cli-workflow.md)) across the entire project.

> For historical reference on the original terse structure, see [`CurrentStucture.md`](CurrentStucture.md).

---

## Core Operating Principles

### 1. Architect-Led Vibecoding Loop (`Describe → Delegate → Direct`)
- **Describe:** State exact rules, numeric boundaries, non-LLM guardrails, and intent before editing code.
- **Delegate:** Generate or update specs, modular Python code, configs, and tests while keeping work scoped to the lesson directory.
- **Direct:** Walk through wired graphs, conditionals, and spec alignment critically after each change so boundary bugs (e.g., `>=` vs `>`) never compound.

### 2. Spec-Driven Development (SDD) & Gherkin Scenarios
- Every technical lesson has a checked-in specification at `specs/<topic>.md` as its **single source of truth** (code is treated as regenerable from the spec).
- Every spec must include **four elements**:
  1. **Background ("Why"):** Intent and rationale—especially why deterministic boundaries or security checks sit outside the LLM.
  2. **Visual Architecture:** A Mermaid flowchart showing nodes, conditional branches, and human-in-the-loop pauses.
  3. **Pinned Versions:** Explicit dependency versions (preventing training-cutoff API drift).
  4. **Full Technical Design & Gherkin Scenarios:** Schemas, node/tool contracts, and `Feature` / `Scenario` / `Given` / `When` / `Then` acceptance criteria acting as the **Definition of Done**.
- Keep follow-up prompts short and anchored to artifacts (e.g., *"Review `specs/<topic>.md` and update Scenario 2"*).

### 3. Bridging the Domain Knowledge Gap (`agents-cli` & Skills)
- Do **not** fall back to legacy ADK 1.x patterns (`SequentialAgent` chains) where ADK 2.0 `Workflow` and `RequestInput` apply.
- Leverage the installed `google-agents-cli-*` domain skills in `~/.agents/skills/` (especially `google-agents-cli-adk-code`, `google-agents-cli-eval`, `google-agents-cli-observability`, `google-agents-cli-deploy`) together with the project-level [`refine-lesson-guide`](.agents/skills/refine-lesson-guide/SKILL.md) skill.

### 4. Single Self-Explanatory Lesson Guide (No `docs/` Subfolder)
When converting or creating a lesson:
- Place **one** self-explanatory markdown guide directly in the **lesson root** (`<module>/<lesson>/<topic-slug>.md`), and remove any fragmented `docs/01-*.md`, `docs/02-*.md`, `docs/03-*.md` files.
- Every guide **must** include:
  1. **Purpose of This Document** & **What This Document Covers** right at the top.
  2. **Concept-first explanations** teaching *why* each tool, pattern, or API exists before showing commands or code.
  3. **End-to-End Walkthrough** connecting the concepts directly to the lesson's `specs/`, code modules, configs, and `tests/` using accurate relative links from the lesson root.
  4. **Local Verification** instructions showing how to run tests and demos offline.
  5. **Applying These Principles From Scratch** at the end of the guide, explaining the concrete steps to adopt that lesson's concepts and setup in any brand-new generic project.

### 5. Offline Verification & Safety Boundaries
- Unit tests in `tests/test_<topic>.py` (`unittest`) must map **1-to-1** to the Gherkin scenarios in `specs/<topic>.md` and run offline without external network/API credentials.
- After editing any lesson, run `python -m unittest discover -s tests -v` (and any local demo script) inside that lesson directory and report only directly observed results.
- Keep commands and file changes inside the workspace; never run global installs or live cloud/LLM deployments unless the user explicitly asks.
- Update [`PROGRESS.md`](PROGRESS.md) whenever a lesson conversion is completed.
