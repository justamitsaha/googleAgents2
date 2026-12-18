# Spec: Production Architectural Pillars for Memory Systems

## 1. Background ("Why")

Prototypes calling synchronous LLM extractors inline inside user endpoints fail immediately under real production traffic: bursty chats saturate LLM quotas, concurrent turns overwrite each other's updates without version checks, transient 429/503 glitches drop user memories, and naive client-side multi-region writes create split-brain state that breaks memory consolidation.

The three enterprise memory pillars isolate every one of these failure modes cleanly:
- **Pillar 1 (Decoupling):** Both real-time (`enqueue_online`) and historical (`enqueue_batch`) ingestion return cleanly from bounded queues without waiting on LLM workers or failing when downstream extractors are unhealthy.
- **Pillar 2 (Resilience Under Load):** Bounded queue backpressure (`BufferError`), throttled `batch_limit` draining, optimistic locking (`commit_cas()` raising `OptimisticLockError` on stale `expected_version`), deterministic exponential backoff (`BackoffPolicy`), and Dead-Letter Queue (`DeadLetterEntry`) isolation prevent cascading outages and silent data loss.
- **Pillar 3 (Global Consistency):** A single logical datastore (`ReplicatedLogicalStore`) handles internal multi-region replication atomically across regions while rejecting direct client writes to individual replicas (`PermissionError`).

## 2. Visual Architecture

```mermaid
flowchart LR
    App[User-Facing Agent] -->|Non-blocking Enqueue\nOnline / Batch| Q[(Buffered Event Queue)]
    Q -->|Throttled Worker| Retry{Exponential Backoff\nRetry Policy}
    Retry -->|Success| Store[Single Logical Datastore\nOptimistic Locking CAS]
    Retry -->|Exhausted| DLQ[(Dead-Letter Queue)]
    Store -->|Internal Multi-Region Sync| R1[(us-central1)] & R2[(europe-west1)] & R3[(asia-northeast1)]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `uuid`, `json`, `unittest`)
- **Default Regions Modeled:** `("us-central1", "europe-west1", "asia-northeast1")`
- **Default Resilience Policy:** `BackoffPolicy(base_delay_s=0.1, factor=2.0, max_retries=3)`, `max_queue_size=100`, CAS retries up to `5` attempts

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `ReplicatedLogicalStore` | Consistent multi-region datastore | Implements `read(key, region)`, `commit_cas(key, new_fact, expected_version)` raising `OptimisticLockError` on mismatch, and `write_direct_replica_forbidden()` raising `PermissionError` |
| `BackoffPolicy` | Deterministic retry schedule | `delay_for_attempt(i) = round(base_delay_s * (factor ** i), 4)` without blocking sleeps in unit tests |
| `MemoryQueueWorker` | Decoupled resilient queue worker | `enqueue_online()`, `enqueue_batch()`, `drain(batch_limit)`; enforces `max_queue_size` (`BufferError`), retries `TransientLLMError`, routes exhausted/permanent errors to `dead_letter_queue`, commits via CAS retry |

**Distributed Consistency & Resilience Invariants:**
1. Enqueue operations never execute extraction synchronously and never throw extractor exceptions to callers.
2. Stale `expected_version != actual_version` raises `OptimisticLockError` without mutating any replica.
3. Transient errors retry up to `max_retries` times using exponential delays before quarantining into `dead_letter_queue`; remaining queue items continue draining cleanly.
4. After any `commit_cas()` succeeds, every replica in `regions` reflects the identical `MemoryRecord` version immediately.

## 5. Gherkin Scenarios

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
