# Context Cost & Optimization Specification

## 1. Background
- **Purpose**: Quantify token, dollar cost, latency, and context-window overflow impacts of naive full-history prompts, and implement the three cost-control strategies: **Progressive Disclosure**, **Compaction**, and **Contextual Retrieval**.

## 2. Naive vs Optimized Context Architecture

```mermaid
flowchart LR
    subgraph NAIVE["Naive (Unbounded Log + Preloaded Prompt)"]
        N1["Monolithic Prompt + Entire Wiki + Full History"] --> N2["O(N^2) Tokens -> High Cost, Slow Latency, Window Overflow"]
    end
    subgraph OPT["Optimized Context Pipeline"]
        PD["1. Progressive Disclosure (Active step rules only)"] --> COMP["2. Compaction (Bounded history + pinned facts)"]
        CR["3. Contextual Retrieval (Query-time tool lookup)"] --> COMP
        COMP --> OUT["Bounded Tokens -> Low Cost, Fast Latency, High Signal"]
    end
```

## 3. Gherkin Scenarios

```gherkin
Feature: Evaluating and Optimizing Agent Context Cost

  Scenario: Unbounded conversation history overflows window and spikes cumulative cost
    Given a small max_context_window and 12 long conversation turns
    When simulating naive full-history replay
    Then later turns exceed max_context_window and fail
    And cumulative input tokens scale quadratically across turns

  Scenario: Compaction stays within window while preserving pinned critical facts
    Given 12 long turns with a pinned critical fact ("order_id=ORD-900")
    When CompactionStrategy condenses history under history_cap_tokens
    Then compacted history stays below history_cap_tokens
    And the pinned critical fact remains present

  Scenario: Progressive disclosure loads step instructions only when that step unlocks
    Given a 2-step workflow (Step 1: Verify Identity, Step 2: Process Refund)
    When the workflow is on Step 1
    Then Step 2 rules and data are excluded from the prompt
    And completing Step 1 discloses Step 2 rules into the next payload

  Scenario: Contextual retrieval fetches only matching external docs at query time
    Given an external knowledge store with 10 domain articles
    When the user asks about "customs duty fees"
    Then only the matching customs article is injected, saving tokens over preloading all 10
```
