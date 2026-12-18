# Workspace Agent Guide (`googleAgents2`)

## Purpose
This repository curates a self-explanatory, concept-driven AI agent development curriculum. Every lesson explains *why* concepts, boundaries, and APIs work the way they do rather than dumping a terse list of commands.

> Modules 1–7 retain their earlier `specs/`, offline Python modules, and `tests/` for reference. **Going forward, all new lectures are guide-only:** create **only one** self-explanatory markdown guide directly in the lesson root (`<module>/<lesson>/<topic-slug>.md`)—do **not** create `docs/`, `specs/`, Python modules, demo scripts, `configs/`, or `tests/` for new lectures.
>
> For historical context on the legacy structure, see [`CurrentStucture.md`](CurrentStucture.md).

---

## Core Operating Principles

### 1. Guide-Only Deliverables for New Lectures (No `docs/`, Code, Specs, or Tests)
When extracting or authoring any new lesson from `webpage/`:
- Place **one** self-explanatory markdown guide directly in the **lesson root** (`<module>/<lesson>/<topic-slug>.md`).
- Do **not** generate `docs/01-*.md`, `specs/`, standalone Python modules, demo scripts, `configs/`, or `tests/` folders.
- Every new guide **must** include:
  1. **Purpose of This Document** & **What This Document Covers** right at the top.
  2. **Concept-First Explanations:** Teach *why* each idea, boundary, or API exists before showing illustrative snippets or commands, supported by a Mermaid architecture/flow diagram where helpful.
  3. **Applying These Principles From Scratch:** Close with concrete, actionable steps to adopt the lesson's ideas (including SDD, deterministic boundaries, and offline verification when implementing in a separate real project).

### 2. Bridging the Domain Knowledge Gap (`agents-cli` & ADK 2.0)
- Keep all documented APIs, architecture notes, and examples aligned with current ADK 2.0 (`Workflow`, `RequestInput`) and `agents-cli` conventions rather than legacy ADK 1.x patterns (`SequentialAgent` chains).
- Consult the installed `google-agents-cli-*` skills in `~/.agents/skills/` (such as `google-agents-cli-adk-code`, `google-agents-cli-eval`, `google-agents-cli-observability`, `google-agents-cli-deploy`) whenever a lesson covers those domains.

### 3. Working With Existing Implementation Lessons (Modules 1–7)
- Existing files in Modules 1–7 remain intact as-is.
- Only if the user explicitly asks to modify an existing lesson in Modules 1–7 that already contains `specs/` and `tests/`: maintain spec/test alignment, run `python -m unittest discover -s tests -v` offline inside that lesson directory, and report only directly observed results.

### 4. Safety & Progress Tracking
- Keep commands and file changes inside the workspace; never run global installs or live cloud/LLM deployments unless the user explicitly asks.
- Update [`PROGRESS.md`](PROGRESS.md) whenever a lesson is added or refined.
