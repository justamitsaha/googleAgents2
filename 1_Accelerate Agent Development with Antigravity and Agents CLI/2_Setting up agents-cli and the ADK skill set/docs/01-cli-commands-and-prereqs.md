# Core CLI Commands, Prerequisites & Auth

## Two Execution Paths
- **Coding-agent path**: Prompt Antigravity to run CLI commands during a build chat (accelerated by loaded skills).
- **Standalone path**: Run commands directly in a terminal. Both produce identical output.

## Core `agents-cli` Commands
| Phase | Command | Purpose |
|---|---|---|
| Init | `agents-cli scaffold create` | Scaffold a new ADK project from template |
| Deps | `agents-cli install` | Sync Python dependencies via `uv` |
| Quality | `agents-cli lint` | Run Ruff linting and formatting checks |
| Local UI | `agents-cli playground` | Launch interactive local dev UI with hot reload |
| Local CLI | `agents-cli run` | Run single-turn inference in terminal |
| Eval | `agents-cli eval generate` | Run test cases and capture execution traces |
| Eval | `agents-cli eval grade` | Score traces with LLM-as-judge metrics |
| Deploy | `agents-cli scaffold enhance` | Add a deployment target to an existing project |
| Deploy | `agents-cli deploy` | Package and deploy to Cloud Run or Agent Runtime |

## System Prerequisites
- **Python 3.11+** (`python3 --version`)
- **`uv`** (`uv --version`) — required because `setup` calls `uv tool install`
- **Node.js 18+** (`node --version`) — required by the npm-based skills installer
- **Cloud Deploy only**: Google Cloud SDK (`gcloud`) + Terraform (not needed for local loop)
- **OS**: macOS/Linux run natively; on Windows, use **WSL 2** for the npm-based skills installer.

## Authentication
- **Recommended — Google Cloud ADC**: Grants Gemini inference, Cloud Run deploy, and Session Service (for HITL state). `setup` runs `gcloud auth application-default login` if missing; verify with `gcloud config get-value account`.
- **Fallback — Gemini API Key**: Export `GOOGLE_API_KEY` from Google AI Studio in your shell profile or `.env`. Re-run `uvx google-agents-cli setup` later to switch to Google Cloud credentials without reinstalling skills.
