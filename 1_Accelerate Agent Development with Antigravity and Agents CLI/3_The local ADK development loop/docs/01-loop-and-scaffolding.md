# The ADK Development Loop & Scaffolding

## 7-Step ADK Lifecycle
1. **Scaffold**: Define project goals and generate the starter layout.
2. **Install**: Create local `.venv` and lock exact dependencies (`pyproject.toml` / `uv.lock`).
3. **Build**: Write typed tool functions, instructions, and core agent logic.
4. **Lint**: Run Ruff checks for formatting, types, and silent import errors before testing.
5. **Test**: Verify behavior interactively in the local UI or via terminal checks.
6. **Evaluate**: Grade execution traces with LLM-as-judge; if inconsistent, loop back to **Build (Step 3)**.
7. **Deploy**: Push to production once evaluation scores stabilize.

## Scaffolding Options (`agents-cli scaffold create`)
- **Interactive (`standalone`)**: Prompts for custom templates (e.g., RAG pipeline or A2A agent).
- **Prototype (`--prototype --yes`)**: Skips prompts and generates the minimal starter ADK template.

### Standalone CLI Flow
1. Scaffold: `agents-cli scaffold create <project-name> --yes`
2. Install dependencies (`uv sync`): `agents-cli install` (re-run whenever adding/removing deps like `fastapi`).
3. Add deploy target later without touching `app/agent.py` or `tests/`: `agents-cli scaffold enhance --deployment-target cloud_run`

### Antigravity Prompt Flow
> "Load your `google-agents-cli-scaffold` skill. Create a new directory called `ambient-expense-agent` and initialize it with the ADK starter template. Tell me when it's ready and walk me through the project structure."

## Scaffolded Project Layout
| Path | Role |
|---|---|
| `app/` | Agent code (`app/agent.py`) |
| `tests/` | Unit, integration, and evaluation tests (`tests/eval/`) |
| `pyproject.toml` | Python dependencies managed by `uv` |
| `uv.lock` | Pinned dependency lockfile (commit to git) |
| `Makefile` | Targets for `install`, `playground`, `lint`, `test`, `eval` |
| `README.md` | Project and credential setup docs |
| `.gitignore` | Excludes `.venv`, `.env`, and generated artifacts |
