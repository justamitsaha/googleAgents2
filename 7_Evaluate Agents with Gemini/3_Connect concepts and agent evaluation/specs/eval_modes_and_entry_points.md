# Spec: Eval Modes & Shared Engine Entry Points

## Architecture

```mermaid
flowchart TB
    Dev[Console Wizard\nGuided UI + Dashboards] -->|Identical Eval Request| Engine[Unified Gemini Eval Engine]
    CICD[Gemini Platform SDK\nScriptable CI/CD Runner] -->|Identical Eval Request| Engine

    subgraph Modes[Lifecycle Evaluation Modes]
        Offline[Offline Evaluation\nNew Experiment Wizard\nAd-hoc Dev + CI/CD Regression]
        Online[Online Monitoring\nOnline Monitors Tab\nScheduled Live Traffic Sample]
    end

    Engine --> Offline
    Engine --> Online
    Captured[Captured / Simulated Sessions] --> Offline
    Live[Live Production Traffic] --> Online
```

## Scenarios

```gherkin
Feature: Connecting Offline Evaluation, Online Monitoring, and Shared Entry Points

  Scenario: Console Wizard and Gemini SDK invoke the same engine with identical results
    Given identical captured sessions and grading metrics
    When evaluated once via ConsoleWizardEntryPoint and once via GeminiSDKEntryPoint
    Then both produce identical pass_rate and per-session scores proving engine parity

  Scenario: Offline New Experiment supports both ad-hoc dev checks and CI/CD regression gates
    Given offline sessions evaluated across dev ad-hoc and ci_cd cadences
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
