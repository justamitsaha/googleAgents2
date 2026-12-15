# Spec: Synthetic Single-Turn Diversity & Multi-Turn User Simulation

## Architecture

```mermaid
flowchart TB
    Seeds[Diverse Seeds + Personas + Adversarial Probes] --> Gen[Single-Turn Generator]
    Gen --> Cluster[Topic-Cluster Deduplicator\nPrune Homogenous Over-Representation]
    Cluster --> Audit{Synthetic Auditor\nUnrealistic Check + Workload Skew Gate}

    subgraph MultiTurn[Multi-Turn User Simulation]
        Sim[Simulated User Agent\n1. Persona / 2. Goal / 3. Shift A17->B12] <-->|Multi-Turn Dialogue| Target[Target Chatbot]
        Target --> StateCheck[Verify State Updated to B12 & A17 Cleared]
    end
```

## Scenarios

```gherkin
Feature: Single-Turn Synthetic Diversity, Workload Audit, and Multi-Turn User Simulation

  Scenario: Generating diverse single-turn prompts across personas and pruning topic clusters
    Given product seeds, valid return reasons, and 3 distinct personas
    When SingleTurnSimulator expands prompts and TopicClusterPruner caps max_per_cluster=2
    Then repeated template clusters are trimmed while all persona groups remain represented

  Scenario: Auditing synthetic datasets for unrealistic cases and workload distribution skew
    Given a synthetic batch with 90% refund queries vs target production distribution of 50% refund / 50% billing
    When SyntheticAuditor validates representation and workload skew
    Then workload_distribution_valid is False warning against reporting unadjusted absolute system-level metrics

  Scenario: Running multi-turn SimulatedUserAgent verifying mid-conversation state shift (A17 -> B12)
    Given a SimulatedUserAgent with "impatient_customer" persona, return goal, and shift on turn 2 from "A17" to "B12"
    When conversing with a context-tracking TargetReturnChatbot
    Then active return item transitions cleanly from "A17" to "B12" and goal completes

  Scenario: Catching sticky-state chatbot failures when conversational shift is ignored
    Given a buggy chatbot that locks onto the first mentioned item ID and ignores turn 2 parameter changes
    When run_user_simulation evaluates the transcript
    Then state_shift_handled is False pinning the exact failure on shift turn 2

  Scenario: Producing cold-start and adversarial safety test prompts without live PII
    Given an unlaunched system with zero live logs requiring adversarial jailbreak + policy probes
    When generating synthetic adversarial seeds
    Then realistic edge probes are emitted containing zero email/PII artifacts
```
