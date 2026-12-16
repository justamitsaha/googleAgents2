---
name: refine-lesson-guide
description: >-
  Convert an existing course lesson from fragmented `docs/01..03.md` notes into
  a single self-explanatory conceptual guide in the lesson root, while auditing
  its SDD spec (`specs/<topic>.md`), Gherkin scenarios, ADK 2.0 alignment, and
  offline `unittest` verification. Use whenever the user asks to convert,
  refine, or upgrade the next lesson or a specific module/lesson folder.
---

# Refine Lesson Guide (SDD + Self-Explanatory Teaching)

Use this procedure whenever converting a lesson in `googleAgents2` from the legacy `docs/` summary format into the refined, concept-driven format.

## Steps

1. **Identify the target lesson:**
   - If the user asks to "do the next one" without naming a folder, check `PROGRESS.md` for the next pending lesson.
   - Read all existing files in the target lesson (`docs/*.md`, `specs/*.md`, Python modules, `configs/`, `prompts/`, `tests/*.py`, `Makefile`, `pyproject.toml`).

2. **Check domain skills (Bridge the Domain Knowledge Gap):**
   - If the lesson touches ADK code, evaluation, observability, deployment, scaffolding, or publishing, consult the relevant `~/.agents/skills/google-agents-cli-*` skill before updating specs or code so APIs stay on current ADK 2.0 conventions.

3. **Audit the SDD Spec (`specs/<topic>.md`):**
   Verify the spec contains all four SDD pillars (upgrade it if any are missing or vague):
   - **Background ("Why"):** Explains *why* deterministic guardrails, boundaries, or design choices exist.
   - **Visual Architecture:** A Mermaid flowchart of nodes, branches, and pauses.
   - **Pinned Versions:** Explicit dependency versions (e.g., `Python >=3.11`, `google-adk`, `google-agents-cli`).
   - **Technical Design & Gherkin Scenarios:** Concrete schemas/rules plus `Feature` / `Scenario` / `Given` / `When` / `Then` scenarios as the Definition of Done.
   - *(Note: For pure conceptual/overview lessons with no code or tests, document the conceptual architecture clearly without inventing fake code.)*

4. **Verify Code & 1-to-1 Gherkin Tests (`Direct` phase):**
   - Confirm Python modules and `tests/test_<topic>.py` match every boundary, threshold, and Gherkin scenario in `specs/<topic>.md`.
   - Ensure offline execution works via standard `python -m unittest discover -s tests -v` without live network or LLM calls.

5. **Write the Single Self-Explanatory Guide in the Lesson Root:**
   - Create `<lesson-folder>/<topic-slug>.md` (directly inside the lesson folder, **not** inside `docs/`).
   - **Required sections:**
     1. **Purpose of This Document** & **What This Document Covers** (upfront orientation).
     2. **Concept-Driven Sections:** Explain *why* each idea, tool, or API exists and how it works mentally before showing commands or code.
     3. **Reference Walkthrough:** Map the concepts directly to the actual files in the lesson folder using relative links from the lesson root (e.g., `[specs/...](specs/...)`, `[tests/...](tests/...)`).
     4. **Local Verification:** Exact commands to run the tests and any local demo offline.
     5. **Applying These Principles From Scratch:** Close the guide with a practical, step-by-step checklist showing how to adopt that lesson's concepts in any new generic project from scratch.
   - Remove the fragmented `docs/*.md` files (and the empty `docs/` folder) once their knowledge is completely integrated.

6. **Verify & Update Tracker:**
   - Run `python -m unittest discover -s tests -v` (and any demo script) inside the lesson folder and confirm all tests pass after final edits.
   - Update `PROGRESS.md` to mark the lesson `[x]` done with a link to its new guide.
