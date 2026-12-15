# Workspace Agent Guide (`googleAgents`)

## Purpose
This workspace documents and implements a structured AI agent development curriculum from saved lesson webpages in `webpage/`.
The primary goal is **understanding principles by seeing them both distilled and implemented cleanly** — do **not** run global system installs or execute live cloud/LLM deployments unless explicitly requested.

## Standard Workflow for Every New Lesson
When the user places a new lesson HTML in `webpage/` and asks to process it (e.g., *"now do next"*):
- Use the `process-course-lesson` workspace skill (`.agents/skills/process-course-lesson/SKILL.md`) to inspect the webpage, determine the target folder, fetch any embedded iframe lesson HTML, and extract clean text.

## Target Folder Convention
Infer the module and numbered lesson folder automatically from the wrapper HTML breadcrumbs and `modules` outline (create the folder if it does not exist):
- `<module_number>_<Module Title>\<lesson_number>_<Lesson Title>\`
- Existing modules:
  - `1_Accelerate Agent Development with Antigravity and Agents CLI\`
  - `2_Build with the Managed Agents API on Gemini Platform\`
  - `3_Build Agents with the Agent Development Kit (ADK) in Gemini platform\`
  - `4_Build Agents with Code Execution in Gemini for Business\`
  - `5_Craft ADK Agents with Persistent Memories\`

## Two Required Deliverables per Lesson

### 1. Compact Markdown Notes (`docs/`)
- Point-wise, easy to understand, and **very compact**.
- **Zero redundancy** across files.
- **No fluff**: skip filler introductions, "Key Takeaways", and repetitive summaries.
- Split cleanly into 2–3 logical files (`01-...md`, `02-...md`, `03-...md`).

### 2. Principle Implementation (Code, Specs, Configs, Tests)
- **Spec-Driven Development (SDD)**: Create `specs/<topic>.md` with a Mermaid architecture diagram and Gherkin scenarios (`Feature` / `Scenario` / `Given` / `When` / `Then`).
- **Implementation**: Create clean, modular, single-purpose Python modules, configs (`configs/`), or skill packages (`skills/`) faithfully modeling the lesson's exact APIs, boundaries, and gotchas.
- **Offline Verification**: Map `tests/test_<topic>.py` (`unittest`) 1-to-1 to the Gherkin scenarios and run `python -m unittest discover -s tests -v` (plus any local demo script) so every lesson's code is verified offline without external network/API dependencies.
- **Accuracy**: Only report file paths, implemented behavior, and command/test outputs actually observed after the final edit. If user action is needed (e.g., credentials, global CLI install), list it clearly.
