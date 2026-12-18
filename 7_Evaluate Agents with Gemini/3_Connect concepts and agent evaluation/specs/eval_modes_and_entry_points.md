# Spec: Eval Modes & Shared Engine Entry Points

## 1. Background ("Why")

Agent quality changes across the software lifecycle, so evaluating an agent requires matching the data source and execution cadence to the stage of maturity:

- **Offline Evaluation** (`Evaluation > New experiment wizard`) tests pre-release agent behavior against **captured traces, captured sessions, or simulated sessions**—either **ad-hoc** during interactive development or on a **CI/CD schedule** as an automated regression gate.
- **Online Monitoring** (`Evaluation > Online monitors`) evaluates **live production traffic samples** on a **recurring schedule** after launch to detect quality drift when real users interact with the agent.

Teams often break evaluation consistency when their interactive UI tool and their CI/CD automation compute scores differently. To prevent measurement drift between environments, both the **Google Cloud console wizard** (interactive UI + dashboards) and the **Gemini platform SDK** (scriptable CI/CD runner) must invoke the **exact same underlying Gemini evaluation engine** (`UnifiedGeminiEvalEngine`).

Deterministic lifecycle and source boundaries sit in Python outside any LLM judge:
1. Offline wizard experiments must reject `live_traffic` records so pre-release experiments do not accidentally mix uncurated production streams into reproducible baselines.
2. Online monitors must reject non-`live_traffic` records so production drift alerts reflect real user traffic rather than stale test fixtures.
3. CI/CD release gates (`>= min_ci_pass_rate`) and online drift alerts (`< min_pass_rate`) use explicit numeric comparisons so pass/fail decisions never drift.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| Python | `>=3.11` | Standard-library runtime (`dataclasses`, `typing`, `json`, `unittest`) for offline engine simulation |
| `google-adk` | `==2.16.0` | Target ADK 2.0 agent framework whose traces and sessions are evaluated |
| `google-agents-cli` | `==1.18.0` | Lifecycle CLI (`agents-cli eval run`, `eval generate`, `eval grade`) for live Gemini evaluation workflows |

*(Note: The local module [`eval_engine_entrypoints.py`](../eval_engine_entrypoints.py) and its unit tests use only the Python standard library so all scenarios execute deterministically offline.)*

## 4. Technical Design

### Data Models (`eval_engine_entrypoints.py`)
- `EvalMode = Literal["offline", "online"]`
- `Cadence = Literal["ad_hoc", "ci_cd", "scheduled"]`
- `SessionSample` (frozen dataclass):
  - `session_id: str`
  - `source: Literal["captured", "simulated", "live_traffic"]`
  - `tool_calls_valid: bool`
  - `answer_helpful: bool`
- `EngineResult` (frozen dataclass):
  - `entry_point: str`
  - `mode: EvalMode`
  - `cadence: Cadence`
  - `console_surface: str`
  - `total_sessions: int`
  - `passed_sessions: int`
  - `pass_rate: float`
  - `per_session_passed: tuple[tuple[str, bool], ...]`
- `LifecyclePlan` (frozen dataclass):
  - `stage: str`, `mode: EvalMode`, `cadence: Cadence`, `entry_point: str`, `console_surface: str`

### Component Contracts & Invariants
1. **`UnifiedGeminiEvalEngine.evaluate(*, entry_point, mode, cadence, console_surface, sessions) -> EngineResult`**:
   - Materializes `sessions`; raises `ValueError("Cannot run evaluation on an empty session dataset.")` if empty.
   - Scores each session deterministically as `s.tool_calls_valid and s.answer_helpful`.
   - Computes `pass_rate = round(passed / len(scored), 4)` and preserves per-session `(session_id, passed)` tuples.
2. **`ConsoleWizardEntryPoint(engine)`**:
   - `run_new_experiment_wizard(sessions, *, cadence: Literal["ad_hoc", "ci_cd"] = "ad_hoc") -> EngineResult`:
     - Rejects any session with `s.source == "live_traffic"` by raising `ValueError`.
     - Calls `engine.evaluate` with `entry_point="console_wizard"`, `mode="offline"`, `cadence=cadence`, `console_surface="Evaluation > New experiment wizard"`.
3. **`GeminiSDKEntryPoint(engine, min_ci_pass_rate: float = 0.85)`**:
   - `run_offline_experiment(sessions) -> EngineResult`:
     - Calls `engine.evaluate` with `entry_point="gemini_sdk"`, `mode="offline"`, `cadence="ad_hoc"`, `console_surface="SDK -> Eval Engine"`.
   - `run_ci_regression_gate(sessions) -> tuple[EngineResult, bool]`:
     - Calls `engine.evaluate` with `entry_point="gemini_sdk"`, `mode="offline"`, `cadence="ci_cd"`, `console_surface="Evaluation > New experiment wizard (CI/CD)"`.
     - Returns `(result, result.pass_rate >= self.min_ci_pass_rate)`.
4. **`OnlineMonitorScheduler(engine, *, min_pass_rate: float = 0.85)`**:
   - `run_scheduled_tick(*, tick_label: str, sampler: Callable[[], Iterable[SessionSample]]) -> dict[str, object]`:
     - Calls `sampler()` and rejects any sample with `s.source != "live_traffic"` by raising `ValueError`.
     - Calls `engine.evaluate` with `entry_point="online_monitor_job"`, `mode="online"`, `cadence="scheduled"`, `console_surface="Evaluation > Online monitors"`.
     - Records and returns `{"tick": tick_label, "sample_size": result.total_sessions, "pass_rate": result.pass_rate, "drift_alert": result.pass_rate < self.min_pass_rate}` in `self.history`.
5. **`recommend_evaluation_plan(stage: str) -> LifecyclePlan`**:
   - Routes `"dev_build"` -> `("offline", "ad_hoc", "Console Wizard", "Evaluation > New experiment wizard")`.
   - Routes `"ci_cd_release"` -> `("offline", "ci_cd", "Gemini Platform SDK", "Evaluation > New experiment wizard (CI/CD)")`.
   - Routes `"production_live"` -> `("online", "scheduled", "OnlineMonitorScheduler", "Evaluation > Online monitors")`.
   - Raises `ValueError` for any unsupported stage.
6. **`COURSE_STAGE_MAP`**:
   - 5-stage tuple (`1_orient`, `2_prepare_cases_metrics`, `3_offline_evaluation`, `4_online_monitoring`, `5_optimize`), each mapped to a distinct console surface (`Overview`, `Metrics tab`, `New experiment wizard`, `Online monitors tab`, `ADK + Experiments tab`).

## 5. Gherkin Scenarios

```gherkin
Feature: Connecting Offline Evaluation, Online Monitoring, and Shared Entry Points

  Scenario: Console Wizard and Gemini SDK invoke the same engine with identical results
    Given identical captured sessions and grading metrics
    When evaluated once via ConsoleWizardEntryPoint and once via GeminiSDKEntryPoint
    Then both produce identical pass_rate and per-session scores proving engine parity

  Scenario: Offline New Experiment supports both ad-hoc dev checks and CI/CD regression gates
    Given offline sessions evaluated across dev ad_hoc and ci_cd cadences
    When CI/CD regression detects a pass_rate below the release threshold
    Then the CI/CD gate fails the release while sharing the same offline experiment pipeline

  Scenario: OnlineMonitor scores live production traffic on a recurring schedule
    Given a live production trace sampler configured with a pass_rate threshold
    When recurring scheduled ticks run against incoming traffic samples
    Then OnlineMonitor detects drift once sampled pass_rate falls below threshold

  Scenario: Lifecycle stage router selects the right mode, cadence, entry point, and tab
    Given stages dev_build, ci_cd_release, and production_live
    When querying the recommended evaluation strategy for each stage
    Then dev_build routes to offline Console Wizard, ci_cd_release to offline SDK, and production_live to Online monitors

  Scenario: Course flywheel map links each lifecycle stage to its target deliverable
    Given the end-to-end evaluation progression map
    When inspecting stage sequence from orientation to optimization
    Then every stage maps cleanly without overlapping responsibilities
```
