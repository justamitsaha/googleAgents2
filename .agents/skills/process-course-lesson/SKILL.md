---
name: process-course-lesson
description: >-
  Use this skill whenever the user places a new lesson webpage in `webpage/`
  (or says "now do next" / "placed new file") to inspect breadcrumbs, resolve
  the numbered target folder, download embedded Google Skills iframe content if
  needed, extract clean text, and produce a single self-explanatory root guide
  (`<topic-slug>.md`) plus a `PROGRESS.md` update in one pass—without creating
  `docs/`, `specs/`, Python code, or tests.
---

# Process Course Lesson (Guide-Only Mode)

Use this single-pass workflow whenever a new lesson webpage is added to `webpage/`. Follow [`AGENTS.md`](../../../AGENTS.md): new lectures produce **only** a single self-explanatory root markdown guide—do **not** create `docs/`, `specs/`, Python modules, demo scripts, `configs/`, or `tests/`.

## Steps

1. **Inspect `webpage/` & resolve target folder**:
   Run the helper script to read the saved HTML, print the breadcrumb/outline index, and extract text (or show the `iframe` URL if the file is an outer Google Skills wrapper):
   ```powershell
   python .agents/skills/process-course-lesson/scripts/inspect_and_extract.py
   ```

2. **Fetch embedded iframe HTML (if wrapper-only)**:
   - If the script prints `IFRAME_SRC:` and no inner lesson HTML exists yet in `webpage/`, download the `storage.googleapis.com` URL into `webpage/<Lesson Title>.html`.
   - Try sandboxed first; if DNS/network is blocked in the sandbox, retry with `BypassSandbox: true` using the exact same `toolSummary`.
   - Re-run `inspect_and_extract.py` against the downloaded inner HTML.

3. **Create Target Folder**:
   Use the module number + title and lesson number + title printed by the script (e.g., `8_Module Title\1_Lesson Title\`).

4. **Bridge Domain Knowledge (ADK 2.0 & `agents-cli`)**:
   - Consult the relevant `~/.agents/skills/google-agents-cli-*` skill (`google-agents-cli-adk-code`, `google-agents-cli-eval`, `google-agents-cli-observability`, `google-agents-cli-deploy`, etc.) when the lesson covers ADK, evaluation, observability, or deployment so explanations and snippets stay on current ADK 2.0 / `agents-cli` conventions.

5. **Write One Self-Explanatory Guide in the Lesson Root (`<target>/<topic-slug>.md`)**:
   Do **not** create a `docs/` subfolder, `specs/`, Python files, demos, `configs/`, or `tests/`. Write `<target>/<topic-slug>.md` with:
   1. **Purpose of This Document** & **What This Document Covers** right at the top.
   2. **Concept-First Sections:** Explain *why* each idea, boundary, or API exists before showing illustrative commands or code snippets from the lesson, including a Mermaid diagram where it clarifies architecture or workflows.
   3. **Applying These Principles From Scratch in Any New Project:** End with practical steps explaining how to adopt the lesson's concepts in any brand-new project.

6. **Update Tracker**:
   - Add and mark `[x]` the new lesson in `PROGRESS.md` with a relative link to `<target>/<topic-slug>.md`.
