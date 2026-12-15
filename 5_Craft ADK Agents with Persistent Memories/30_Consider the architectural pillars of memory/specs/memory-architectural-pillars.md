# Spec: Production Architectural Pillars for Memory Systems

## Architecture

```mermaid
flowchart LR
    App[User-Facing Agent] -->|Non-blocking Enqueue\nOnline / Batch| Q[(Buffered Event Queue)]
    Q -->|Throttled Worker| Retry{Exponential Backoff\nRetry Policy}
    Retry -->|Success| Store[Single Logical Datastore\nOptimistic Locking CAS]
    Retry -->|Exhausted| DLQ[(Dead-Letter Queue)]
    Store -->|Internal Multi-Region Sync| R1[(us-central1)] & R2[(europe-west1)] & R3[(asia-northeast1)]
```

## Scenarios

```gherkin
Feature: Decoupled, Resilient, and Globally Consistent Memory Architecture

  Scenario: Non-blocking online and batch queuing decouples callers from worker latency
    Given a user-facing agent enqueueing online turn events and offline batch backfill events
    When enqueue_online and enqueue_batch execute while workers have not run yet
    Then both enqueue calls return immediately in O(1) without blocking or throwing worker errors
    And queued counts reflect buffered pending work cleanly

  Scenario: Optimistic locking detects concurrent version races and prevents lost updates
    Given an existing memory item at version 1 in ReplicatedLogicalStore
    When two workers read version 1 and the second worker attempts write with stale expected_version=1
    Then the stale write fails with OptimisticLockError
    And retrying with the refreshed version=2 merges both updates without data loss

  Scenario: Exponential backoff retries transient errors and routes poison events to DLQ
    Given a BackoffPolicy with base_delay_s=0.1, factor=2.0, max_retries=2
    When an LLM extractor fails twice transiently before succeeding on attempt 3
    Then the worker records delays [0.1, 0.2] and completes the job cleanly
    When an event raises permanent failures exceeding max_retries
    Then the job moves to the Dead-Letter Queue preserving error details and remaining queue keeps draining

  Scenario: Queue capacity and throttled batch size prevent memory service overload
    Given a MemoryQueueWorker with max_queue_size=4 and batch_limit=2
    When a burst exceeds max_queue_size
    Then excess non-critical events are rejected/throttled clearly with BufferError
    And each drain cycle processes at most batch_limit items safely

  Scenario: Internal multi-region replication exposes one consistent logical view across regions
    Given ReplicatedLogicalStore covering ("us-central1", "europe-west1", "asia-northeast1")
    When a transaction commits an updated memory
    Then reads from every region replica match the single committed version immediately
    And direct external writes to individual region replicas are rejected to prevent split-brain
```
