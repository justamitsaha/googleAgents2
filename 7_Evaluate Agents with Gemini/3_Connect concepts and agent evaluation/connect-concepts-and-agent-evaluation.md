# Connecting Concepts and Agent Evaluation

## Purpose of This Document

When teams move an AI agent from local prototyping to CI/CD release pipelines and live production traffic, evaluation often fragments: developers inspect answers manually in one UI, CI scripts run a different grading harness, and production monitoring tracks unrelated heuristics.

**The purpose of this document** is to explain how Gemini platform connects core evaluation concepts across the full agent lifecycle—by separating **Offline Evaluation** from **Online Monitoring**, routing both the **Google Cloud console wizard** and the **Gemini platform SDK** through a **single shared evaluation engine**, and verifying those guarantees offline with Python.

## What This Document Covers

1. **Offline Evaluation vs. Online Monitoring:** Why Gemini separates pre-release testing from production drift detection across data sources, console triggers, and execution cadences.
2. **Shared Eval Engine Entry Points:** Why interactive UI exploration and automated CI/CD gates must invoke the exact same evaluation engine.
3. **Lifecycle Stage Routing & The Five-Stage Progression:** How each stage of development maps cleanly to a mode, cadence, entry point, and console surface without overlap.
4. **Architecture & End-to-End Walkthrough:** How every concept maps directly to [`specs/eval_modes_and_entry_points.md`](specs/eval_modes_and_entry_points.md), [`eval_engine_entrypoints.py`](eval_engine_entrypoints.py), [`eval_modes_demo.py`](eval_modes_demo.py), and [`tests/test_eval_engine_entrypoints.py`](tests/test_eval_engine_entrypoints.py).
5. **Local Verification & From-Scratch Adoption:** Exact offline test/demo commands and a reusable checklist for applying these patterns in any new agent project.

---

## 1. Offline Evaluation vs. Online Monitoring

An agent's evaluation needs change dramatically before and after launch. Before launch, you control the inputs and want repeatable baselines so you can safely iterate on prompts, tools, and orchestration. After launch, real users generate unpredictable queries and traffic patterns can shift over time.

Gemini platform therefore splits agent evaluation by lifecycle stage across **two complementary modes**:

| Dimension | Offline Evaluation | Online Monitoring |
|---|---|---|
| **Data source** | Captured traces, captured sessions, or simulated sessions | Live production traffic sample |
| **Console trigger** | `Evaluation page > New experiment wizard` | `Evaluation page > Online monitors` tab |
| **Execution cadence** | **Ad-hoc** during development; **CI/CD scheduled** for regression gates | **Recurring schedule** in production |
| **When to use** | While building and testing pre-release logic *(Module 5 focus)* | Once serving real users to catch live drift *(Module 6 focus)* |

### Why Enforcing the Data Boundary Matters
Mixing pre-release fixtures with live traffic corrupts both workflows:
- **Offline Evaluation** depends on fixed or controlled datasets (`"captured"` or `"simulated"` sessions) so two candidate versions of an agent are compared on identical inputs. Evaluating uncurated live traffic inside a pre-release experiment breaks reproducibility.
- **Online Monitoring** exists specifically to detect quality drift in real user interactions (`"live_traffic"` samples) on a recurring schedule—alerting the team when sampled `pass_rate` drops below a production threshold.

---

## 2. Shared Eval Engine Entry Points

If an interactive UI dashboard scores traces with one implementation and a CI/CD script scores them with another, passing an ad-hoc check in the console gives no guarantee that CI/CD will pass.

Gemini solves this by exposing **two distinct entry points** that invoke the **exact same underlying Gemini evaluation engine**, guaranteeing consistent measurements across environments:

- **Google Cloud console wizard**
  - Guided UI workflow with prompts and built-in dashboards.
  - Ideal for interactive exploration, ad-hoc experiments, and manual inspection.
- **Gemini platform SDK**
  - Scriptable, code-first entry point (`CI/CD` friendly).
  - Ideal for repeatable offline regression runs triggered automatically on code or prompt changes.

*(In live ADK workflows managed with `google-agents-cli`, `agents-cli eval run`—or split `agents-cli eval generate` + `agents-cli eval grade`—likewise runs datasets against configured metrics and thresholds so local checks and CI gates share identical grading behavior.)*

Because both entry points send an identical evaluation request into the unified engine, any dataset produces the exact same `pass_rate` and per-session pass/fail outcomes regardless of whether a human clicked through the wizard or a CI runner executed the SDK.

---

## 3. Lifecycle Stage Routing & The Evaluation Flywheel

Rather than guessing which tool or tab to open at a given moment, you can route each lifecycle stage to a single mode, cadence, entry point, and console surface:

1. **`dev_build` (Interactive Development):** Routes to **Offline** mode with **ad-hoc** cadence via the **Console Wizard** (`Evaluation > New experiment wizard`).
2. **`ci_cd_release` (Automated Release Gate):** Routes to **Offline** mode with **CI/CD** cadence via the **Gemini Platform SDK** (`Evaluation > New experiment wizard (CI/CD)`), blocking release whenever `pass_rate < min_ci_pass_rate`.
3. **`production_live` (Post-Launch Drift Detection):** Routes to **Online** mode with **scheduled** cadence via **`OnlineMonitorScheduler`** (`Evaluation > Online monitors`), firing a drift alert whenever `pass_rate < min_pass_rate`.

Across the broader evaluation curriculum, these capabilities form a five-stage progression where each stage owns a distinct console surface:

| Stage | Focus | Console Surface |
|---|---|---|
| `1_orient` | Core terminology, console tour, lifecycle map | `Overview` |
| `2_prepare_cases_metrics` | Author EvalCases and reusable Metrics | `Metrics tab` |
| `3_offline_evaluation` | Ad-hoc & CI/CD experiments on traces/sims | `New experiment wizard` |
| `4_online_monitoring` | Scheduled live production traffic scoring | `Online monitors tab` |
| `5_optimize` | Fix issue clusters in ADK & re-evaluate | `ADK + Experiments tab` |

---

## Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Dev["Console Wizard\nGuided UI + Dashboards"] -->|"Identical Eval Request"| Engine["Unified Gemini Eval Engine"]
    CICD["Gemini Platform SDK\nScriptable CI/CD Runner"] -->|"Identical Eval Request"| Engine
    Sched["OnlineMonitorScheduler\nRecurring Production Job"] -->|"Identical Eval Request"| Engine

    subgraph Modes["Lifecycle Evaluation Modes"]
        Offline["Offline Evaluation\nNew Experiment Wizard\nAd-hoc Dev + CI/CD Regression"]
        Online["Online Monitoring\nOnline Monitors Tab\nScheduled Live Traffic Sample"]
    end

    Engine --> Offline
    Engine --> Online
    Captured["Captured or Simulated Sessions"] --> Offline
    Live["Live Production Traffic"] --> Online
```

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/eval_modes_and_entry_points.md`](specs/eval_modes_and_entry_points.md) — defines the architectural rationale, Mermaid topology, pinned environment versions, component contracts, and 5 Gherkin acceptance scenarios.
- **Core Evaluation Engine & Entry Points:** [`eval_engine_entrypoints.py`](eval_engine_entrypoints.py) — standard-library Python model of the unified engine, both entry points, scheduled online monitoring, lifecycle stage router, and course stage map.
- **End-to-End Demo Script:** [`eval_modes_demo.py`](eval_modes_demo.py) — exercises engine parity, CI/CD threshold gating, healthy vs. drifted online ticks, and lifecycle routing in a single JSON report.
- **Gherkin-Mapped Unit Tests:** [`tests/test_eval_engine_entrypoints.py`](tests/test_eval_engine_entrypoints.py) — 5 tests mapped 1-to-1 to the spec's Gherkin scenarios plus a smoke test for `run_demo()`.

### Code Walkthrough (`eval_engine_entrypoints.py`)

1. **`UnifiedGeminiEvalEngine.evaluate(...)`:**
   Accepts any non-empty iterable of `SessionSample` objects (`source` in `{"captured", "simulated", "live_traffic"}`), scores each session as `tool_calls_valid and answer_helpful`, rounds `pass_rate` to 4 decimal places, and returns an immutable `EngineResult`.
2. **`ConsoleWizardEntryPoint`:**
   `run_new_experiment_wizard` enforces the offline boundary by raising `ValueError` if any sample has `source == "live_traffic"`, then delegates to `UnifiedGeminiEvalEngine` targeting `"Evaluation > New experiment wizard"`.
3. **`GeminiSDKEntryPoint`:**
   - `run_offline_experiment` invokes the exact same engine for ad-hoc SDK runs.
   - `run_ci_regression_gate` runs with `cadence="ci_cd"` and returns `(result, result.pass_rate >= self.min_ci_pass_rate)`, failing the release gate whenever pass rate drops below the configured threshold (default `0.85`).
4. **`OnlineMonitorScheduler`:**
   `run_scheduled_tick` invokes a live traffic `sampler`, rejects any non-`"live_traffic"` sample with `ValueError`, scores the sample via `UnifiedGeminiEvalEngine`, appends a snapshot to `history`, and sets `drift_alert = result.pass_rate < self.min_pass_rate`.
5. **`recommend_evaluation_plan` & `COURSE_STAGE_MAP`:**
   `recommend_evaluation_plan(stage)` maps `"dev_build"`, `"ci_cd_release"`, and `"production_live"` to their `LifecyclePlan` (raising `ValueError` on unknown stages), while `COURSE_STAGE_MAP` enumerates all 5 progression stages with non-overlapping console surfaces.

### Observed Demo Flow (`eval_modes_demo.py`)

Running `run_demo()` evaluates a 3-session offline dataset (`2/3` passing, `pass_rate = 0.6667`) through both `ConsoleWizardEntryPoint` and `GeminiSDKEntryPoint`, confirming `parity_exact_match: true` and failing the `0.80` CI gate (`ci_passed: false`). It then runs two scheduled online ticks at threshold `0.80`: `hour_01` (`pass_rate: 1.0`, `drift_alert: false`) and `hour_02` (`pass_rate: 0.5`, `drift_alert: true`).

---

## Local Verification

Run the offline unit test suite and demo script from inside this lesson directory (no network access or cloud credentials required):

```powershell
python -m unittest discover -s tests -v
python eval_modes_demo.py
```

---

## Applying These Principles From Scratch in Any New Project

1. **Standardize on One Evaluation Engine:** Ensure both interactive notebook/UI inspections and automated CI scripts call the exact same scoring function or CLI (`agents-cli eval run` / `eval grade`) so metrics never diverge across environments.
2. **Enforce Dataset Source Boundaries:** Tag every evaluation record with its provenance (`captured`, `simulated`, or `live_traffic`) and reject mismatched sources in code before scoring begins.
3. **Gate Releases Explicitly in CI/CD:** Configure deterministic pass-rate thresholds (for example via `eval_config.yaml` or `--fail-under METRIC=SCORE`) so regressions fail builds automatically rather than relying on manual sign-off.
4. **Schedule Lightweight Online Monitoring:** Sample live production traffic on a recurring cadence against the same quality definitions and trigger drift alerts when sampled scores fall below your production bar.
5. **Document Stage Ownership:** Maintain a lightweight lifecycle routing table (`dev_build` -> offline interactive, `ci_cd_release` -> offline automated gate, `production_live` -> scheduled online monitor) so every team member knows which surface to use at each phase.
