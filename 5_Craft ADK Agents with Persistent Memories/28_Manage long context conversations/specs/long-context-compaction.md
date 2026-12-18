# Spec: Long-Context Conversation Management

## 1. Background ("Why")

Replaying an unbounded multi-turn session transcript into every model call hits context-window limits, inflates token cost quadratically, increases time-to-first-token latency, and introduces distracting noise into reasoning. Yet destructively deleting old turns would destroy auditability and user history.

ADK solves both problems through **non-destructive context reduction + watermarked background compaction**:
- **Read-only trimming & token budgeting:** `ContextFilterPlugin` (last *N* turns) and `TokenBudgetTruncator` (backward token budget) slim the inference payload cleanly without mutating immutable session storage.
- **Watermarked recursive summarization (`EventsCompactionConfig`):** By persisting `covered_through_idx` and folding `prior_summary + newly_uncompacted_delta` in the background while retaining `overlap_size` newest turns verbatim, already-compacted turns are never re-summarized twice.
- **Multi-signal triggers & strict boundary checks:** Supporting count-based (`compaction_interval`), time-based (`idle_timeout_seconds`), and event-based (`subgoal_completed`) triggers while rejecting invalid bounds (`overlap_size >= compaction_interval` or `num_invocations_to_keep < 1`) prevents runaway jobs and silent drop bugs.

## 2. Visual Architecture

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

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `json`, `unittest`)
- **ADK App & Plugin Reference:** `google.adk.apps.App`, `google.adk.plugins.context_filter_plugin.ContextFilterPlugin`, `google.adk.apps.app.EventsCompactionConfig`
- **Default Config Bounds:** `compaction_interval=5`, `overlap_size=1`, `idle_timeout_seconds=900.0`, `estimate_tokens(text) = max(1, (len(text) + 3) // 4)`

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `ContextFilterPlugin` | Sliding-window invocation filter | Keeps newest `num_invocations_to_keep` turns (`>= 1`, else `ValueError`) without deleting stored events |
| `TokenBudgetTruncator` | Backward token capper | Accumulates newest turns while `used + turn.token_count() <= max_tokens` (`>= 1`, else `ValueError`) |
| `EventsCompactionConfig` | Compaction threshold & overlap spec | Enforces `compaction_interval >= 1` and `0 <= overlap_size < compaction_interval` |
| `PersistedCompactionSummary` | Recursive checkpoint store | Tracks `summary_text`, `covered_through_idx`, `summarizer_calls`, `total_raw_events_compacted` |
| `App` | Lifecycle & context assembler | Evaluates `count_interval`, `time_idle`, and `event_subgoal` triggers; runs `flush_background_compaction()` over `events[start_idx:new_covered]` and serves `summary + tail` in `build_model_context()` |

**Watermark & Trigger Invariants:**
1. Under `compaction_interval=5, overlap_size=1`, turns 1..5 compact turns `0..3` (`covered_through_idx=4`), leaving turn 5 verbatim; turns 6..10 fold prior summary + turns `4..8` (`covered_through_idx=9`), compacting 9 unique events total across 2 summarizer calls without re-reading turns 1..4.
2. Pending jobs flush asynchronously via `flush_background_compaction()`, keeping user responses non-blocking.
3. Invalid bounds (`num_invocations_to_keep < 1` or `overlap_size >= compaction_interval`) raise `ValueError` at initialization.

## 5. Gherkin Scenarios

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
