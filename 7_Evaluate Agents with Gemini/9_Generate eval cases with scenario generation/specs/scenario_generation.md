# Spec: Scenario Generation, Agent Registry, and Case Specification

## Architecture

```mermaid
flowchart TB
    Reg[Agent Registry\nImmutable Snapshot: Instructions + Tools + Model] -->|Required Baseline Target| Gen[Scenario Generator\nSimulate Sessions Option]
    Guidance[Generation Guidance\nEdge Cases & Target Behaviors] --> Gen
    Gen --> Table[Configuration Table\nStarting Prompt + Hidden Conversation Plan + Agent Data]
    Manual[Edit / Add Manual Cases] --> Table
    Table --> Sim[Multi-Turn Simulation\nAgent Sees Only Starting Prompt]
    Reg -->|v1 vs v2 Snapshot| Sim
```

## Scenarios

```gherkin
Feature: Scenario Generation, Agent Registry Snapshots, and Eval Case Specifications

  Scenario: Simulation requires at least one frozen Agent Registry version snapshot
    Given an empty AgentRegistry with zero registered versions
    When attempting to generate or run a scenario simulation
    Then RuntimeError blocks execution until an immutable AgentVersion is registered

  Scenario: Scenario generator synthesizes cases from agent tools, instructions, and guidance
    Given an AgentVersion with lookup_resource and check_status tools and outage/disambiguation guidance
    When ScenarioGenerator generates candidate cases
    Then produced cases exercise vague instance disambiguation, Cloud SQL log routing, and GKE escalation

  Scenario: Generated case hides conversation_plan from the evaluated agent turn view
    Given a GeneratedEvalCase containing a starting_prompt and a hidden conversation_plan
    When inspecting the initial agent view versus the User Simulator view
    Then the agent receives only starting_prompt while conversation_plan remains strictly hidden

  Scenario: Configuration table allows editing generated cases and appending manual cases
    Given a populated EvaluationConfigTable
    When updating an existing conversation_plan and adding a custom compliance edge case
    Then edits persist cleanly without losing other generated rows

  Scenario: Registered versions v1 and v2 execute comparably on identical generated cases
    Given frozen versions v1 (initial) and v2 (improved clarification instruction) in AgentRegistry
    When comparing v1 vs v2 across the same Configuration table cases
    Then both versions execute deterministically and v2 improves pass_rate over v1
```
