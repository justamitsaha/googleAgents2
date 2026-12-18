---
name: refine-lesson-guide
description: >-
  Refine an existing course lesson into a single self-explanatory conceptual guide
  in the lesson root (`<topic-slug>.md`), auditing any existing `specs/` and
  offline `unittest` suite if already present in that folder. Use when the user
  asks to refine or upgrade a specific existing module/lesson folder.
---

# Refine Lesson Guide

Use this procedure when asked to refine an existing lesson folder in `googleAgents2`. Per [`AGENTS.md`](../../../AGENTS.md), do **not** generate new Python implementations, demos, `specs/`, or `tests/` for new lectures; audit specs/tests only if the target lesson already contains them.

## Steps

1. **Identify & inspect the target lesson:**
   - Read the existing files in the target lesson (`docs/*.md`, `<topic-slug>.md`, plus any pre-existing `specs/*.md`, Python modules, or `tests/*.py`).
2. **Check domain skills (`agents-cli` & ADK 2.0):**
   - Consult the relevant `~/.agents/skills/google-agents-cli-*` skill when the lesson covers ADK code, evaluation, observability, or deployment so explanations align with current ADK 2.0 conventions.
3. **Verify existing specs/tests (if pre-existing in the folder):**
   - If the lesson already includes `specs/<topic>.md` and `tests/test_<topic>.py`, ensure the spec covers Background, Visual Architecture, Pinned Versions, Technical Design, and Gherkin Scenarios, and run `python -m unittest discover -s tests -v` offline inside the folder.
   - If the lesson is guide-only, do **not** create `specs/`, code, or `tests/`.
4. **Write/update the single self-explanatory guide (`<target>/<topic-slug>.md`):**
   - Place it directly in the lesson root and delete any legacy `docs/` subfolder.
   - Include: `Purpose of This Document`, `What This Document Covers`, concept-first sections explaining *why* before commands/code, architecture/walkthrough links (if applicable), and `Applying These Principles From Scratch in Any New Project`.
5. **Update Tracker:**
   - Mark `[x]` in `PROGRESS.md` with a relative link to `<target>/<topic-slug>.md`.
