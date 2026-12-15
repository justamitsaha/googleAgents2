# Spec: Gemini Console Evaluation Layout & Data Map

## Architecture

```mermaid
flowchart TB
    Root[Google Cloud Console > Agents] --> Dep[Deployments > gcp_support_agent]
    Root --> EvalPage[Separate Evaluation Page\nControl Center]

    subgraph DepTabs[Deployment Tabs]
        Dash[Dashboard Tab\nSession & Invocation Counts]
        Traces[Traces Tab\nRaw Sessions & Turn-by-Turn Traces]
        Rev[Revisions & Identity Tabs]
        EvalTab[Deployment Evaluation Tab\nTrend Charts After Monitors Run]
    end
    Dep --> DepTabs

    subgraph EvalTabs[Evaluation Page Tabs]
        Metrics[Metrics Tab\nDefine & Reuse Grading Rules]
        Exp[Experiments Tab\nStart Offline Runs & Reports]
        Mon[Online Monitors Tab\nScheduled Live Traffic Scoring]
    end
    EvalPage --> EvalTabs

    Traces -.->|Supplies Recorded Data| Exp
    Traces -.->|Supplies Live Samples| Mon
    Mon -->|Populates Trend Charts| EvalTab
```

## Scenarios

```gherkin
Feature: Gemini Platform Console Navigation and Data Inspection

  Scenario: Routing operator tasks to the exact console surface without confusion
    Given an operator managing gcp_support_agent in Google Cloud Console > Agents
    When routing actions across defining metrics, launching offline runs, inspecting turn traces, reading counts, and viewing monitor trends
    Then each action resolves unambiguously to its owning page and tab

  Scenario: Dashboard zero session and invocation counts block evaluation readiness
    Given a freshly deployed gcp_support_agent with zero recorded sessions and invocations on the Dashboard tab
    When checking evaluation data readiness
    Then readiness fails reporting that zero activity counts mean no data is available to evaluate

  Scenario: Deployment Evaluation trend charts require an active Online monitor
    Given the Deployment > Evaluation tab before any Online monitor has run
    When reading quality trends before vs after creating and running an Online monitor
    Then trends remain empty prior to monitor execution and populate once monitor runs record scores

  Scenario: Evaluation Page enforces Experiments, Metrics, and Online monitors separation
    Given the separate Evaluation page control center
    When authoring a reusable Metric, launching an offline Experiment, and scheduling an Online monitor
    Then each operation executes cleanly on its dedicated tab and surfaces recorded reports

  Scenario: Traces tab exposes raw multi-turn sessions for turn-by-turn inspection
    Given recorded invocations in gcp_support_agent
    When opening a session ID on the Traces tab
    Then operators inspect ordered turn inputs, tool calls, and replies matching Dashboard counts
```
