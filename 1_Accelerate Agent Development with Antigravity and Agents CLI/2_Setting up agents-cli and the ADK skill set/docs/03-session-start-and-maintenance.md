# Session-Start Pattern & Toolchain Maintenance

## Session-Start Pattern
Every ADK session in Antigravity should confirm three things upfront:
1. ADK skills are installed and loaded for the active phase.
2. Local credentials (`.env` with `GOOGLE_API_KEY` or Google Cloud ADC) are configured.
3. Target API is explicitly pinned to **ADK 2.0** (`google-adk>=2.0.0a0` graph `Workflow` API, not 1.x `SequentialAgent`/`LlmAgent`).

### Standard Session-Start Prompt
> "Install the agents-cli toolchain and its ADK skills so you can help me build an ADK agent. Run `uvx google-agents-cli setup`, then confirm with `agents-cli info` and tell me which skills are now available. Load your `google-agents-cli-adk-code` and `google-agents-cli-workflow` skills and confirm they're active. For this project we use ADK 2.0 (`google-adk>=2.0.0a0`), so use the new graph `Workflow` API not the 1.x `SequentialAgent` or `LlmAgent` style. Then set up local authentication in a `.env` file using either a Google AI Studio API key or my Google Cloud project for Gemini platform."

### Mid-Session Drift Recovery
- If generated code reverts to 1.x patterns in a long chat, context has diluted the skills.
- Re-issue the skill-loading prompt and re-state the ADK 2.0 graph `Workflow` API immediately.

## Toolchain Maintenance
Run after major ADK releases so skills match the installed SDK:
1. `agents-cli update` — refreshes skill files in `~/.agents/skills/`.
2. `uv tool upgrade google-agents-cli` — upgrades the CLI binary.
3. **Restart the coding agent** so updated skills reload from disk.

## Team Version Pinning
- Pin `google-adk` in each project's `pyproject.toml`.
- Pin the CLI across teammates with `uv tool install google-agents-cli==<version>` and document it in onboarding docs.
