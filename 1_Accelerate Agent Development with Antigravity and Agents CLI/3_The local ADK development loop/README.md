# Ambient Expense Agent (Local ADK Development Loop)

Reference implementation of the standard `agents-cli` scaffolded layout (`app/`, `tests/`, `pyproject.toml`, `Makefile`, `tests/eval/`).

## Credentials Setup (Do Not Commit `.env`)
Copy `.env.example` to `.env` and choose one option:
- **Google Cloud ADC (recommended)**: `gcloud auth application-default login`
- **Gemini API Key (fallback)**: set `GOOGLE_API_KEY` (or `GEMINI_API_KEY`) in `.env`

## Local Development Loop
1. `make install` — sync dependencies (`uv sync` via `agents-cli install`)
2. `make lint` — run Ruff checks (`agents-cli lint`)
3. `make playground` — open local ADK dev UI (`http://localhost:8080`)
4. `make test` — run unit verification over the 5 evaluation scenarios
5. `make eval` — run `agents-cli eval generate` + `agents-cli eval grade`
6. `make enhance-cloud-run` — add deployment config when evaluation scores reach `5.0`
