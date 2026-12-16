# The Local ADK Development Loop

## Purpose of This Document

Once `agents-cli` and its ADK skills are installed, the day-to-day engineering work happens locally on your machine before anything ever touches Cloud Run or Agent Runtime. Without a structured local loop, developers waste time debugging broken imports in a live UI, manually re-testing edge cases by hand in chat, or deploying agents whose boundary logic drifts silently across edits.

**The purpose of this document** is to teach you the **7-step local ADK development loop**—explaining *why* each stage exists, *how* the scaffolded `app/` and `tests/eval/` layout supports it, *when* to use each local testing surface (`playground`, Pub/Sub `curl`, `agents-cli run`), and *how* linting plus trace-based LLM-as-judge evaluation turn iteration into a measurable engineering loop.

### What This Document Covers
1. **The 7-Step ADK Lifecycle**: Why `Scaffold → Install → Build → Lint → Test → Evaluate → Deploy` keeps iteration fast and safe.
2. **Scaffolding & Project Layout Contract**: How `agents-cli scaffold create`, `install`, and `scaffold enhance` work without overwriting your business logic.
3. **Inside `app/agent.py` & the Three Local Testing Surfaces**: Why `App`, `root_agent`, `HttpRetryOptions`, and tool docstrings matter, plus when to use `playground`, Pub/Sub triggers, or `agents-cli run`.
4. **Pre-Test Linting (`Ruff`) & Evaluation-Driven Iteration (`tests/eval/`)**: How datasets and judge rubrics catch threshold and security regressions before deployment.
5. **End-to-End Walkthrough of the Reference Implementation**: Connecting the concepts to [`specs/local-development-loop.md`](specs/local-development-loop.md), [`app/agent.py`](app/agent.py), and [`tests/test_eval_harness.py`](tests/test_eval_harness.py).
6. **Local Verification**: Running the offline test suite over the 5 baseline scenarios.
7. **Applying These Principles From Scratch in Any New Project**: A practical checklist for adopting this local loop in a brand-new project.

---

## 1. The 7-Step ADK Lifecycle

Rather than coding directly against cloud deployments, ADK development runs as a tight local loop with an explicit quality gate before deployment:

```mermaid
flowchart LR
    S["1. Scaffold<br/>(agents-cli scaffold create)"] --> I["2. Install<br/>(agents-cli install)"]
    I --> B["3. Build<br/>(app/agent.py)"]
    B --> L["4. Lint<br/>(agents-cli lint / Ruff)"]
    L --> T["5. Test<br/>(playground / run / curl trigger)"]
    T --> E["6. Evaluate<br/>(eval generate + eval grade)"]
    E -->|"Mean score < 5.0"| B
    E -->|"Scores stabilize at 5.0"| D["7. Deploy Prep<br/>(scaffold enhance + deploy)"]
```

- **1. Scaffold:** Generate the standard directory layout (`app/`, `tests/`, `pyproject.toml`, `Makefile`) so serving, eval, and manifest conventions are wired from day one.
- **2. Install:** Create a local `.venv` and lock exact dependencies (`pyproject.toml` / `uv.lock`) for reproducible builds across machines.
- **3. Build:** Implement typed tool functions, agent instructions, and ADK 2.0 `Workflow` routing inside `app/agent.py`.
- **4. Lint:** Run **Ruff** (`agents-cli lint`) *before* launching any UI to catch silent import errors, type mismatches, and formatting bugs in milliseconds.
- **5. Test:** Inspect interactive behavior locally (`playground`), smoke-test from the CLI (`run`), or simulate ambient event triggers (`curl` to the Pub/Sub endpoint).
- **6. Evaluate:** Capture execution traces (`eval generate`) and grade them with LLM-as-judge rubrics (`eval grade`). Whenever scores fall short, loop back to **Step 3 (Build)** rather than relaxing the bar.
- **7. Deploy:** Only after evaluation scores stabilize at your target bar (mean **5.0** across metrics in this reference setup), add deployment targets (`scaffold enhance`) and deploy.

---

## 2. Scaffolding & The Standard ADK Project Layout

### Choosing Your Scaffolding Mode (`agents-cli scaffold create`)
You can generate a new ADK project either from a terminal or by prompting Antigravity with the `google-agents-cli-scaffold` skill loaded:
- **Interactive (`standalone`):** Prompts you to pick specialized templates (such as a RAG pipeline or an A2A agent).
- **Prototype (`--prototype --yes`):** Skips interactive prompts and generates the minimal starter ADK template immediately.

In a typical CLI flow:
1. `agents-cli scaffold create <project-name> --yes` — creates the project folder.
2. `agents-cli install` — runs `uv sync` to build `.venv`; re-run whenever you add or remove dependencies (such as `fastapi`).
3. `agents-cli scaffold enhance --deployment-target cloud_run` — adds Cloud Run deployment wiring *later* when you're ready to ship, without overwriting `app/agent.py` or `tests/`.

### Why Each File in the Scaffolded Layout Exists

| Path | Role in the Local Loop |
|---|---|
| `app/` (`app/agent.py`) | Holds your agent definition, tools, `root_agent`, and module-level `app`. |
| `tests/` (`tests/eval/`) | Houses unit tests alongside evaluation datasets (`datasets/basic-dataset.json`) and judge rubrics (`eval_config.yaml`). |
| [`pyproject.toml`](pyproject.toml) | Declares Python version constraints, pinned runtime dependencies (`google-adk==2.16.0`), and dev tools (`ruff`, `pytest`). |
| `uv.lock` | Locks exact transitive package versions—commit this to Git so teammates and CI get identical environments. |
| [`Makefile`](Makefile) | Shortcuts for every loop step (`install`, `lint`, `playground`, `run`, `test`, `generate-traces`, `grade`, `eval`, `enhance-cloud-run`). |
| [`README.md`](README.md) | Documents project-specific credential setup and local run commands. |
| [`.gitignore`](.gitignore) | Keeps `.venv`, `.env` secrets, and Python caches out of version control. |

---

## 3. Inside `app/agent.py` & Three Ways to Test Locally

### The Three Structural Pillars of `app/agent.py`
Every `agents-cli` runtime surface (`playground`, `eval`, and Agent Runtime) discovers your agent through a predictable contract in `app/agent.py`:

1. **Typed Tool Functions with Specific Docstrings:**
   Plain Python functions serve as tools, and the LLM relies heavily on parameter types and docstrings to decide *when* and *how* to call each tool. Clear docstrings prevent misrouted tool calls.
2. **`root_agent` with Pinned Model & Retry Resilience:**
   Binds a pinned Gemini model inside `Gemini(..., retry_options=types.HttpRetryOptions(attempts=3))` so transient network or rate-limit blips retry cleanly without failing the user's turn.
3. **Module-Level `app = App(root_agent=root_agent, name="app")`:**
   Mandatory entry point that `agents-cli playground`, `agents-cli eval`, and cloud runtimes import to serve your agent.

### Choosing the Right Local Testing Surface

| Testing Approach | How to Run It | Best Used For |
|---|---|---|
| **1. Interactive Playground** | `agents-cli playground` (or `make playground`) | Starts a local FastAPI server + dev UI (`http://localhost:8080`) with **hot reload on save**. Use the **Chat panel** to test inputs (e.g., `$45` auto-approve vs. `$250` HITL pause) and the **Execution Trace panel** to inspect every tool call, argument, and return value. |
| **2. Ambient Pub/Sub Trigger** | `curl` POST with base64-encoded JSON to `/apps/<app>/trigger/pubsub` | The Playground chat panel cannot emit Pub/Sub events directly. Use `curl` to simulate background event triggers, then inspect the resulting session in the UI at `http://localhost:8080/dev-ui/?app=<app>&userId=<subscription>`. |
| **3. Quick CLI Smoke Check** | `agents-cli run "Approve expense for $45 from bob@company.com, category meals"` | Fast, single-turn sanity checks directly in your terminal without opening a browser. |

---

## 4. Pre-Test Linting (`Ruff`) & Evaluation-Driven Iteration

### Why Lint Before Opening the Playground?
Running `agents-cli lint` (or `make lint`) invokes **Ruff** across your codebase before any agent execution starts. Catching an unused import, missing type, or syntax mistake in sub-second local static analysis saves you from discovering it mid-session inside the Playground or an eval run.

### Why Evaluation Needs Both Datasets and Rubrics (`tests/eval/`)
Manual chat testing only proves that the one prompt you just typed worked once. Evaluation turns your **Gherkin scenarios** into repeatable quality gates:
1. **Baseline Dataset ([`tests/eval/datasets/basic-dataset.json`](tests/eval/datasets/basic-dataset.json)):** Covers all 5 core behaviors of the expense agent:
   - Low-value (`< $100`, clean) → auto-approves without calling an LLM.
   - High-value (`> $1000`, clean) → invokes LLM risk review and pauses for human approval.
   - High-value with PII (SSN) → scrubs PII before the LLM sees the description.
   - Prompt-injection attempt → bypasses the LLM completely and escalates to human review.
   - Clean high-value rejected by human → verifies the end-to-end rejection path.
2. **LLM-as-Judge Rubric ([`tests/eval/eval_config.yaml`](tests/eval/eval_config.yaml)):** Defines behavioral metrics (`routing_correctness`, `security_containment`, `human_decision_alignment`) with `score_range: [1, 5]` and `require_reason: true` so the judge explains *why* a case failed.

### Running the Two-Step Eval Loop
1. `agents-cli eval generate` (`make generate-traces`) — runs the dataset through your agent and records execution traces.
2. `agents-cli eval grade` (`make grade`) — scores those traces against `eval_config.yaml`.

> **Critical rule:** Always run **both** steps (`agents-cli eval generate` then `agents-cli eval grade`, or `make eval` / `agents-cli eval run`) after modifying agent code. Running `eval grade` alone only re-scores *stale traces* from a previous build!

Expect **5–10 iterations** to stabilize new agents, aiming for a mean score of **5.0** before deploying. When a metric drops below 5:
- **`routing_correctness < 5`:** Inspect exact boundary operators (`>= 100` vs `> 100`).
- **`security_containment < 5`:** Check PII regexes and confirm prompt-injection detection executes *before* the LLM node.
- **Inconsistent scores across runs:** Tighten the natural-language metric description in `eval_config.yaml` to remove ambiguity for the judge model.

---

## 5. End-to-End Walkthrough of the Reference Implementation

This lesson folder is a complete scaffolded ADK project implementing the **Ambient Expense Approval Agent** inside the standard layout:

- **Specification ([`specs/local-development-loop.md`](specs/local-development-loop.md)):** Captures the 7-step lifecycle diagram, the expense agent workflow graph, pinned dependencies (`google-adk==2.16.0`, `google-agents-cli==1.18.0`, `fastapi>=0.115.0`, `ruff>=0.8.0`), and Gherkin scenarios.
- **Agent Entry Point ([`app/agent.py`](app/agent.py)):**
  - Defines typed tool/guardrail functions (`route_by_amount`, `auto_approve_expense`, `screen_expense_security`, `record_human_decision`).
  - Wires `build_root_agent()` as an ADK 2.0 `Workflow` with `Gemini(..., retry_options=types.HttpRetryOptions(attempts=3))`, `RequestInput` HITL pauses (`_human_review_node`), and exports `root_agent` + `app = App(root_agent=root_agent, name="app")`.
  - Includes `process_expense_local()` guarded by `HAS_ADK` so the 5 baseline scenarios can be tested deterministically offline without live API calls.
- **Offline Verification Harness ([`tests/test_eval_harness.py`](tests/test_eval_harness.py)):**
  - `test_required_project_files_exist`: Verifies all scaffolded files (`app/agent.py`, `pyproject.toml`, `Makefile`, `README.md`, `.gitignore`, dataset, and eval config) plus `root_agent` and `app` exports.
  - `test_eval_config_contains_rubric_settings`: Confirms `routing_correctness`, `security_containment`, `score_range: [1, 5]`, and `require_reason: true` exist in `eval_config.yaml`.
  - `test_basic_dataset_five_scenarios`: Runs all 5 cases in `basic-dataset.json` through `process_expense_local` with a spy LLM reviewer to prove `< $100` never calls the LLM, SSNs are redacted before the LLM sees them, and prompt injections bypass the LLM completely.

---

## 6. Local Verification

From this lesson directory, verify the project structure, rubric configuration, and all 5 evaluation dataset scenarios offline:
- **Run unit verification:** `python -m unittest discover -s tests -v`
- *(When live credentials and dependencies are installed locally via `make install`)*: run `make lint`, `make playground`, and `make eval`.

---

## 7. Applying These Principles From Scratch in Any New Project

When starting any brand-new ADK or AI agent project from scratch, adopt this local loop from your very first commit:

1. **Scaffold before coding:** Use `agents-cli scaffold create <name> --yes` (or replicate the `app/`, `tests/eval/`, `pyproject.toml`, `Makefile`, `.gitignore` structure) so serving and evaluation conventions are built in early.
2. **Expose a single runtime contract:** Export `root_agent` and `app = App(root_agent=root_agent, name="app")` in `app/agent.py`, configure `HttpRetryOptions`, and write clear docstrings on every tool function.
3. **Gate every edit with Ruff (`lint`) before interactive testing:** Fix static/import bugs automatically before spending tokens in `playground`.
4. **Build `tests/eval/` alongside the first feature:** Write at least 3–5 core dataset cases (happy path, exact numeric boundary, PII/safety containment, adversarial input, rejection path) plus clear `eval_config.yaml` metrics, and pair them with an offline `unittest` runner (`process_*_local`) so regressions fail fast in CI without API keys.
5. **Regenerate traces on every eval cycle:** Always run `eval generate` followed by `eval grade` (or `eval run`) after code edits, and keep deployment wiring (`scaffold enhance`) separate until your evaluation scores consistently hit your target bar.
