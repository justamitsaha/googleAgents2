# Setting Up `agents-cli` and the ADK Skill Set

## Purpose of This Document

Installing a CLI tool is easy; setting up an AI-assisted development environment that stays reliable across sessions, teammates, and framework releases is harder. Without explicit prerequisites, credential setup, and phase-based skill loading, coding assistants silently fail during setup or drift back to outdated **ADK 1.x** patterns halfway through a long build.

**The purpose of this document** is to explain *why* each prerequisite, authentication option, and `agents-cli` skill exists, *how* the session-start and drift-recovery workflow keeps Antigravity locked onto **ADK 2.0**, and *how* those rules are modeled and tested offline in this lesson's verification suite.

### What This Document Covers
1. **Why `agents-cli` Uses One Shared Toolchain for Humans and Agents**: How the same lifecycle commands serve both terminal workflows and Antigravity build chats.
2. **System Prerequisites & Authentication Choices**: What each tool (`Python 3.11+`, `uv`, `Node.js 18+`, `gcloud`) enables and how **Google Cloud ADC** compares with a **Gemini API Key (`GOOGLE_API_KEY`)**.
3. **Installing & Loading the 7 ADK Skills by Phase**: How `uvx google-agents-cli setup` populates `~/.agents/skills/` and why loading only the active phase's skill prevents context bloat.
4. **Session-Start Pattern, Drift Recovery & Version Pinning**: How to start every ADK 2.0 session cleanly, recover when long conversations dilute context, and keep skills synchronized across a team.
5. **End-to-End Walkthrough of the Reference Files**: How [`specs/setup-and-skills.md`](specs/setup-and-skills.md), [`verify_setup.py`](verify_setup.py), [`prompts/session-start.md`](prompts/session-start.md), and [`tests/test_verify_setup.py`](tests/test_verify_setup.py) work together.
6. **Local Verification**: How to run the unit tests and machine diagnostics offline.
7. **Applying These Principles From Scratch in Any New Project**: A reusable checklist for bootstrapping `agents-cli`, credentials, pinned dependencies, and setup verification in a brand-new project.

---

## 1. One Lifecycle Toolchain for Both Humans and Agents

When working with Antigravity, you can invoke `agents-cli` in two ways that produce identical results:
- **Coding-agent path:** Prompt Antigravity inside a build chat to run CLI commands (accelerated by the skills it loaded from `~/.agents/skills/`).
- **Standalone terminal path:** Run the exact same `agents-cli` commands directly in your shell for manual inspection, CI scripts, or quick debugging.

Because both paths share one CLI surface, nothing is hidden inside proprietary IDE magic. Each command maps to a distinct stage of the agent lifecycle:

| Lifecycle Phase | Command | Why This Command Exists |
|---|---|---|
| **Init** | `agents-cli scaffold create` | Generates a consistent ADK project structure from a verified template instead of ad-hoc files. |
| **Dependencies** | `agents-cli install` | Syncs pinned Python dependencies reproducibly via `uv`. |
| **Code Quality** | `agents-cli lint` | Runs Ruff linting and formatting checks before you commit or deploy. |
| **Local UI** | `agents-cli playground` | Launches an interactive local dev UI with hot reload for inspecting multi-turn behavior. |
| **Local CLI** | `agents-cli run` | Executes single-turn inference directly in the terminal for fast smoke testing. |
| **Evaluation** | `agents-cli eval generate` | Runs evaluation cases and captures execution traces. |
| **Grading** | `agents-cli eval grade` | Scores captured traces with LLM-as-judge metrics. |
| **Deploy Prep** | `agents-cli scaffold enhance` | Adds a deployment target (and infrastructure wiring) to an existing project. |
| **Deploy** | `agents-cli deploy` | Packages and deploys the agent to Cloud Run or Agent Runtime. |
| **Diagnostics** | `agents-cli info` | Confirms the CLI detects the local project and installed skills. |

---

## 2. System Prerequisites & Authentication Choices

### Why Each Prerequisite Is Required
Before running setup, four core tools (plus optional cloud tooling) must be present on your machine:

1. **Python 3.11+ (`python3 --version`):** Minimum runtime required by the ADK 2.0 `Workflow` API.
2. **`uv` (`uv --version`):** Required because `agents-cli` setup installs the CLI globally in an isolated environment using `uv tool install`, avoiding conflicts with system Python packages.
3. **Node.js 18+ (`node --version`):** Required by the npm-based skills installer that downloads the skill files into `~/.agents/skills/`. On Windows, run the npm-based skills installer inside **WSL 2** if native setup hits compatibility issues.
4. **Google Cloud SDK (`gcloud`) + Terraform *(Cloud Deploy only)*:** Only needed once you move off your laptop to deploy to Google Cloud; not required for the local development loop.

### Choosing Authentication: Google Cloud ADC vs. Gemini API Key
Local ADK agents still call Gemini models (or Vertex AI services) during live runs, so you need one of two authentication paths (documented in [`.env.example`](.env.example)):

- **Option A (Recommended) — Google Cloud Application Default Credentials (ADC):**
  - Grants access to **Gemini inference**, **Cloud Run deployment**, and the **Session Service** (needed for persisting Human-in-the-Loop `RequestInput` pause/resume state).
  - Setup runs `gcloud auth application-default login` if credentials are missing; verify with `gcloud config get-value account` and configure Vertex AI environment variables (`GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`).
- **Option B (Fallback) — Gemini API Key (`GOOGLE_API_KEY`):**
  - Fastest way to test inference locally using a key from Google AI Studio in `.env` or your shell profile.
  - *Switchable later:* You can start with `GOOGLE_API_KEY` and re-run `uvx google-agents-cli setup` later to switch to Google Cloud credentials without reinstalling the skills.

---

## 3. Setup, Verification & Phase-Based Skill Loading

### What `uvx google-agents-cli setup` Actually Does
Running the single setup command:

```bash
uvx google-agents-cli setup
```

performs three actions in sequence:
1. Verifies your local authentication configuration (Google Cloud ADC or API key).
2. Installs `agents-cli` globally via `uv tool install` so `agents-cli` is available on your `PATH`.
3. Downloads **7 domain-specific skill files** into `~/.agents/skills/` using the `agentskills.io` standard.

After setup finishes, verify it from two angles:
1. **`agents-cli --version`** confirms the CLI binary is on your `PATH` (for example, `agents-cli, version 0.1.2` or the pinned `1.18.0` package).
2. **`agents-cli info`** confirms all 7 skills are detected locally.
3. **Antigravity verification:** Ask Antigravity directly: *"Run `agents-cli info` and tell me which skills are now available."*

> **Common setup fixes:** If setup fails silently or throws a Node version error, install or upgrade **Node.js 18+** and re-run setup. If `agents-cli info` reports a missing skill, re-run `uvx google-agents-cli setup`.

### Why You Load the 7 ADK Skills by Phase
Antigravity discovers `~/.agents/skills/` automatically, but loading every skill simultaneously wastes context window budget and dilutes the instructions that matter right now. Instead, keep **`google-agents-cli-workflow`** active as your baseline lifecycle guide and load **only the single phase skill** matching your current task:

| Skill Name | What Knowledge It Supplies | When to Load It |
|---|---|---|
| `google-agents-cli-workflow` | Lifecycle rules, project conventions, model selection, troubleshooting | **Always active** across phases |
| `google-agents-cli-scaffold` | `create`, `enhance`, and `upgrade` commands, project templates, deploy targets | Starting a project or adding a deploy target |
| `google-agents-cli-adk-code` | ADK 2.0 Python API: agents, tools, `Workflow` graph, callbacks, state, `RequestInput` | Writing or editing `agent.py` |
| `google-agents-cli-eval` | Evaluation dataset structure, LLM-as-judge metrics, grading & score reading | Building or running the eval harness |
| `google-agents-cli-deploy` | Container builds, Artifact Registry, Cloud Run / Agent Runtime / GKE, IAM, rollback | Deploying off your laptop |
| `google-agents-cli-observability` | OpenTelemetry tracing, logs, and monitoring setup | Adding telemetry and debugging traces |
| `google-agents-cli-publish` | Registering and publishing agents to Gemini Enterprise / Agent Registry | Publishing a finished agent |

---

## 4. Session-Start Pattern, Drift Recovery & Version Pinning

### The Three Checks at the Start of Every ADK Session
A freshly opened coding-agent chat has no memory of yesterday's setup choices. To prevent the agent from guessing APIs or writing **ADK 1.x** (`SequentialAgent` / `LlmAgent` chains), every ADK session should confirm three things upfront (see [`prompts/session-start.md`](prompts/session-start.md)):
1. **Skills are installed and loaded** for your active build phase (`google-agents-cli-workflow` + e.g. `google-agents-cli-adk-code`).
2. **Local credentials** (Google Cloud ADC or `.env` with `GOOGLE_API_KEY`) are configured.
3. **Target API is explicitly pinned to ADK 2.0** (`google-adk>=2.0.0a0`, pinned in this repo to `2.16.0`), emphasizing the graph `Workflow` API and `RequestInput` rather than 1.x sequential chains.

### Recovering from Mid-Session Drift
In long coding chats, earlier instructions and loaded skills can get diluted by context compaction. If you notice generated code slipping back to ADK 1.x patterns:
- **Stop editing immediately.**
- Re-issue the **Mid-Session Drift Recovery Prompt** from [`prompts/session-start.md`](prompts/session-start.md) to reload `google-agents-cli-adk-code` and `google-agents-cli-workflow` and restate the ADK 2.0 graph `Workflow` API constraint before continuing.

### Keeping Skills & Versions Aligned Across a Team
- **Upgrade after major ADK releases:** Run `agents-cli update` (refreshes `~/.agents/skills/`) followed by `uv tool upgrade google-agents-cli` (upgrades the CLI binary), then **restart your coding agent** so the refreshed skill files reload from disk.
- **Pin both SDK and CLI versions:** Pin `google-adk` inside each project's [`pyproject.toml`](pyproject.toml) (`google-adk==2.16.0`), and pin the CLI globally across teammates (`uv tool install google-agents-cli==1.18.0`) so everyone generates against the same templates and skills.

---

## 5. End-to-End Walkthrough of the Reference Files

Rather than leaving setup as a prose checklist, this lesson encodes the rules using **Spec-Driven Development (SDD)** so your machine readiness can be checked deterministically offline:

```mermaid
flowchart TD
    PRE["Check Prerequisites: Python 3.11+, uv, Node.js 18+"] --> AUTH{"Auth configured?"}
    AUTH -->|"Google Cloud ADC or GOOGLE_API_KEY"| SETUP["uvx google-agents-cli==1.18.0 setup"]
    AUTH -->|"Missing"| ERR_AUTH["Warn: Run gcloud auth ADC or set GOOGLE_API_KEY in .env"]
    SETUP --> VERIFY["Verify: agents-cli --version, agents-cli info, 7 skills in ~/.agents/skills/"]
    VERIFY --> READY["Run session-start prompt in Antigravity"]
```

### How [`verify_setup.py`](verify_setup.py) Models the Spec
1. **Phase Skill Selector (`skills_for_phase`):** Maps build phases (`scaffold`, `code`, `eval`, `deploy`, `observability`, `publish`) to `("google-agents-cli-workflow", "<phase-skill>")` and rejects unknown phases with `ValueError`.
2. **Skills Directory Check (`check_skills_dir`):** Inspects `~/.agents/skills/` for all 7 `REQUIRED_SKILLS` directories and returns exact `present` and `missing` lists.
3. **Auth Detector (`check_auth` & `default_adc_path`):** Checks for the Google Cloud ADC JSON file first (`"gcloud_adc"`), then falls back to `GOOGLE_API_KEY` while rejecting placeholder strings like `"your-gemini-api-key-here"`.
4. **Deterministic Remediation (`evaluate_environment` & `run_diagnostics`):** Probes `python` (`>=3.11`), `uv`, `node` (`>=18.0.0` via `parse_semver`), and `agents-cli`, returning `"READY"` when everything passes or `"INCOMPLETE"` with the exact fix commands.

### Lesson Files at a Glance

| File | Purpose |
|---|---|
| [`specs/setup-and-skills.md`](specs/setup-and-skills.md) | SDD blueprint: background rationale, Mermaid setup flow, pinned versions, module contracts, and 3 Gherkin verification scenarios. |
| [`verify_setup.py`](verify_setup.py) | Offline diagnostic script modeling prerequisite probes, auth detection, `~/.agents/skills/` checks, and phase-based skill selection. |
| [`tests/test_verify_setup.py`](tests/test_verify_setup.py) | `unittest` suite mapped 1-to-1 to the 3 Gherkin scenarios plus semver parsing tests. |
| [`prompts/session-start.md`](prompts/session-start.md) | Copy-paste prompts for session start, phase-specific skill loading, and mid-session ADK 2.0 drift recovery. |
| [`.env.example`](.env.example) | Template showing Option A (Vertex AI / Google Cloud ADC) vs. Option B (`GOOGLE_API_KEY`). |
| [`pyproject.toml`](pyproject.toml) | Pinned project dependencies (`google-adk==2.16.0`, `google-agents-cli==1.18.0`). |
| [`Makefile`](Makefile) | Targets for `setup`, `pin-cli`, `update`, `verify`, and `test`. |

---

## 6. Local Verification

Run both the offline unit tests (which mock directories, credentials, and CLI probes) and the live machine diagnostic script from this lesson folder:
- **Run Gherkin-mapped unit tests:** `python -m unittest discover -s tests -v`
- **Inspect your current machine setup:** `python verify_setup.py`

---

## 7. Applying These Principles From Scratch in Any New Project

When starting a brand-new ADK or agent project from scratch, apply this lesson's setup discipline before writing application logic:

1. **Verify machine prerequisites once:** Confirm `Python 3.11+`, `uv`, and `Node.js 18+` (use WSL 2 on Windows for the npm-based skills installer if needed), then run `uvx google-agents-cli==1.18.0 setup` and `agents-cli info`.
2. **Pin toolchain & SDK versions in `pyproject.toml`:** Lock `requires-python = ">=3.11"`, `google-adk==<version>`, and `google-agents-cli==<version>` immediately so every developer and agent session targets the same APIs.
3. **Provide `.env.example` (never commit `.env`):** Document both Google Cloud ADC (`GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`) and `GOOGLE_API_KEY` fallback, and add `.env` to `.gitignore`.
4. **Add a reusable `prompts/session-start.md` (or `AGENTS.md` rule):** Record the exact phase skills (`google-agents-cli-workflow` + phase skill) and ADK 2.0 API constraint so any teammate can start a clean session or recover from mid-session drift in one paste.
5. **Automate onboarding checks:** Include a lightweight `verify_setup.py` (or `make verify`) plus unit tests for your environment contract so new contributors learn within seconds what prerequisite, skill, or credential is missing.
