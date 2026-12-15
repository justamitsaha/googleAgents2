# Spec: Agent Evaluation Core Concepts & Quality Flywheel

## Architecture

```mermaid
flowchart LR
    Agent[Deployed ADK Agent\nCloud Support Triage] --> Session[Session\nMulti-turn Conversation]
    Session --> Trace1[Trace 1..N\nImmutable Inputs / Tool Calls / Output]
    Cases[EvalCase Set\nPrompt + Expected Tools + Ref Answer] --> Suite[EvaluationSuite]
    Metrics[Metrics\nPrereq Defined First] --> Suite
    Trace1 --> Suite
    Suite --> Exp[Experiment\nOffline Tab Report]
    Suite --> Mon[OnlineMonitor\nScheduled Traffic Sample]
    Exp --> Clusters[IssueCluster Analyzer\nGroup Recurring Root Causes]
    Mon --> Clusters
    Clusters --> Opt[Optimize ADK Instructions & Tools]
    Opt -->|Next Quality Flywheel Lap| Agent
```

## Scenarios

```gherkin
Feature: Core Gemini Agent Evaluation Concepts and Quality Flywheel Loop

  Scenario: Trajectory and tool-call grading catches flaws masked by fluent final text
    Given two multi-turn Cloud Support triage sessions that produce the same polite final reply
    When Session A calls "escalate_ticket(priority='high')" and Session B calls "close_ticket(priority='low')"
    Then traditional final-text evaluation scores both sessions as passing
    But agent evaluation fails Session B for wrong tool selection and mismatched parameters

  Scenario: Metrics must be defined before running any Experiment or OnlineMonitor
    Given an EvaluationSuite configured with zero registered Metrics
    When invoking run_experiment or run_online_monitor
    Then RuntimeError rejects the run because Metrics are required prerequisites

  Scenario: Sessions preserve ordered immutable Trace invocations across turns
    Given a DeployedAgent executing two sequential turns inside a single Session
    When inspecting the Session after completion
    Then it contains 2 ordered Trace objects whose recorded tool calls and inputs are immutable

  Scenario: Failures across traces are grouped into IssueClusters by recurring root cause
    Given an Experiment report containing multiple failed traces across sessions
    When IssueCluster analysis inspects wrong_tool and bad_parameter errors
    Then failures sharing the same root cause group into unified clusters with affected case IDs

  Scenario: Completing a Quality Flywheel lap measurably raises day-zero agent quality
    Given a day-zero Cloud Support triage agent with misconfigured tool instructions scoring below 1.0
    When running Evaluate -> Analyze IssueClusters -> Optimize ADK tool instructions -> Re-evaluate
    Then pass_rate improves across Quality Flywheel laps with net positive hill-climbing delta
```
