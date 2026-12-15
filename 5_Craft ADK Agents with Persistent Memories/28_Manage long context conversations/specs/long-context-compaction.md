# Spec: Long-Context Conversation Management

## Architecture

```mermaid
flowchart TB
    Raw[(Immutable Session Storage\nFull Events History)] --> Mode{Context Reduction Strategy}
    Mode -->|ContextFilterPlugin\nlast N turns| Slice[Read-Only Sliding Window]
    Mode -->|Token Truncator\nbackward budget| Tok[Newest Turns <= max_tokens]
    Mode -->|EventsCompactionConfig\nCount / Idle / Subgoal Trigger| BG[Async Background\nRecursive Summarizer]

    BG -->|prior summary + delta events| Sum[(Persisted Summary +\nWatermark Index + overlap_size)]
    Sum --> Render[Model Context = Summary +\nUncompacted Tail Turns]
    Slice & Tok & Render --> LLM[LLM Call]
```

## Scenarios

```gherkin
Feature: Long-Context Trimming, Truncation, Recursive Compaction, and Triggers

  Scenario: Sliding window ContextFilterPlugin limits model payload without deleting storage
    Given a Session storing 10 completed invocations
    When ContextFilterPlugin(num_invocations_to_keep=3) prepares model context
    Then only the latest 3 invocations are sent to the model
    And the underlying Session storage still retains all 10 invocations untouched

  Scenario: Backward token truncation enforces predefined token ceiling
    Given a multi-turn session totaling more than max_tokens=40
    When TokenBudgetTruncator runs backward from newest to oldest turn
    Then included turns sum to <= 40 tokens and retain the most recent exchanges

  Scenario: Recursive summarization with compaction_interval, overlap_size, and watermarking
    Given an App configured with EventsCompactionConfig(compaction_interval=5, overlap_size=1)
    When turns 1 through 5 complete and background compaction flushes
    Then turns 1..4 are compacted into a persisted summary while turn 5 remains verbatim as overlap
    When turns 6 through 10 complete and background compaction flushes again
    Then recursive summarization folds prior summary + newly uncompacted turns 5..9 without re-summarizing turns 1..4

  Scenario: Firing compaction via count-based, time-based, and event-based triggers
    Given pending uncompacted turns below compaction_interval
    When idle duration exceeds idle_timeout_seconds OR a subgoal completion event arrives
    Then background compaction triggers without requiring turn count threshold

  Scenario: Rejecting invalid filter and compaction parameters
    Given num_invocations_to_keep < 1 OR overlap_size >= compaction_interval
    Then initialization raises ValueError
```
