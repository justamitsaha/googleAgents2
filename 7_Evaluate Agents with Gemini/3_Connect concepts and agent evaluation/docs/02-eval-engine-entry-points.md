# Shared Eval Engine Entry Points

Both entry points invoke the **exact same underlying Gemini evaluation engine**, guaranteeing consistent measurements across environments:

- **Google Cloud console wizard**
  - Guided UI workflow with prompts and built-in dashboards.
  - Ideal for interactive exploration, ad-hoc experiments, and manual inspection.
- **Gemini platform SDK**
  - Scriptable, code-first entry point (`CI/CD` friendly).
  - Ideal for repeatable offline regression runs triggered automatically on code or prompt changes.
