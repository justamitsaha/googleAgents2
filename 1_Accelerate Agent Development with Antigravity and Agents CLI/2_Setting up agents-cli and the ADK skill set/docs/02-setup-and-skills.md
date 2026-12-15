# Setup, Verification & ADK Skill Set

## Automated Setup
```bash
uvx google-agents-cli setup
```
- Verifies credentials.
- Installs `agents-cli` globally via `uv tool install`.
- Downloads **7 skill files** into `~/.agents/skills/`.

## Verification Steps
1. `agents-cli --version` → confirms CLI is on `PATH` (e.g., `agents-cli, version 0.1.2`).
2. `agents-cli info` → confirms all 7 skills are detected locally.
3. **Antigravity check** → prompt: *"Run `agents-cli info` and tell me which skills are now available."*

## Troubleshooting
- Silent failure or Node version error → install/upgrade Node.js 18+ and re-run setup.
- Missing skill reported → re-run `uvx google-agents-cli setup`.

## The 7 ADK Skills (Load by Phase)
Load only the skills needed for the current build phase to keep context focused.

| Skill | Provides | Load When |
|---|---|---|
| `google-agents-cli-workflow` | Lifecycle rules, project conventions, model selection, troubleshooting | Always active |
| `google-agents-cli-adk-code` | ADK 2.0 Python API: agents, tools, `Workflow` graph, callbacks, state | Writing/editing `agent.py` |
| `google-agents-cli-scaffold` | Project `create`/`enhance`/`upgrade` commands, templates, deploy targets | Starting project or adding deploy target |
| `google-agents-cli-eval` | Eval dataset structure, LLM-as-judge metrics, grading & score reading | Building eval harness |
| `google-agents-cli-deploy` | Container build, Artifact Registry, Cloud Run / Agent Runtime / GKE, IAM, rollback | Deploying off laptop |
| `google-agents-cli-observability` | Telemetry and tracing setup | Telemetry phase |
| `google-agents-cli-publish` | Distribution/registration config (Gemini Enterprise) | Publishing phase |
