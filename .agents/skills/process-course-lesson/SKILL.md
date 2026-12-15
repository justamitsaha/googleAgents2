---
name: process-course-lesson
description: >-
  Use this skill whenever the user places a new lesson webpage in `webpage/`
  (or says "now do next" / "placed new file") to inspect breadcrumbs, resolve
  the numbered target folder, download embedded Google Skills iframe content if
  needed, extract clean text, and produce the `docs/` notes + code implementation.
---

# Process Course Lesson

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
   Use the module number + title and lesson number + title printed by the script (e.g. `2_Build with the Managed Agents API on Gemini Platform\5_Execute the agent and handle results\`).
4. **Deliver Task 1 (`docs/`)**:
   Write 2–3 compact, point-wise, zero-fluff, non-redundant markdown files in `<target>/docs/`.
5. **Deliver Task 2 (Implementation + SDD + Tests)**:
   - Write `<target>/specs/<topic>.md` (Mermaid diagram + Gherkin scenarios).
   - Implement the lesson's principles in modular Python (`configs/`, `skills/` if applicable) that runs offline with stdlib `unittest`.
   - Write `<target>/tests/test_<topic>.py` mapped 1-to-1 to the Gherkin scenarios.
6. **Verify**:
   Run `python -m unittest discover -s tests -v` (and any demo script) inside `<target>` and verify all tests pass before reporting.
