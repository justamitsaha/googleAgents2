# Reusable Antigravity Prompts (ADK 2.0)

## 1. Standard Session-Start Prompt
> Install the `agents-cli` toolchain and its ADK skills so you can help me build an ADK agent. Run `uvx google-agents-cli setup`, then confirm with `agents-cli info` and tell me which skills are now available. Load your `google-agents-cli-adk-code` and `google-agents-cli-workflow` skills and confirm they're active. For this project we use ADK 2.0 (`google-adk>=2.0.0a0`), so use the new graph `Workflow` API, not the 1.x `SequentialAgent` or `LlmAgent` style. Then set up local authentication in a `.env` file using either a Google AI Studio API key or my Google Cloud project for Gemini platform.

## 2. Phase-Specific Skill Loading Prompts
- **Scaffolding**:
  > Load `google-agents-cli-workflow` and `google-agents-cli-scaffold` to scaffold or add deployment targets.
- **Building (`agent.py`)**:
  > Load `google-agents-cli-workflow` and `google-agents-cli-adk-code`. Keep all graph logic on ADK 2.0 `Workflow` + `RequestInput`.
- **Evaluation**:
  > Load `google-agents-cli-workflow` and `google-agents-cli-eval` to build the evaluation dataset and grade traces.
- **Deployment**:
  > Load `google-agents-cli-workflow` and `google-agents-cli-deploy` to package and deploy to Cloud Run or Agent Runtime.

## 3. Mid-Session Drift Recovery Prompt
> Pause edits. Re-load `google-agents-cli-adk-code` and `google-agents-cli-workflow` into active context. Ensure we stay strictly on the ADK 2.0 graph `Workflow` API (`RequestInput`, typed/conditional edges) rather than legacy 1.x patterns.
