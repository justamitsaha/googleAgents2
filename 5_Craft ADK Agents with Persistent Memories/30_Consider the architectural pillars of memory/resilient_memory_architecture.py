"""Offline architecture model: Decoupled Queue, Optimistic Locking, Backoff+DLQ, Multi-Region Store."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Callable


class OptimisticLockError(RuntimeError):
    """Raised when concurrent writer supplies an outdated expected_version."""


class TransientLLMError(RuntimeError):
    """Transient extraction/LLM failure eligible for exponential backoff retries."""


@dataclass(frozen=True)
class MemoryRecord:
    """Versioned fact stored transactionally across internal replicas."""

    key: str
    values: tuple[str, ...]
    version: int


class ReplicatedLogicalStore:
    """Single consistent datastore hiding internal multi-region replication and CAS locking."""

    def __init__(self, regions: tuple[str, ...] = ("us-central1", "europe-west1", "asia-northeast1")) -> None:
        if not regions:
            raise ValueError("At least one region is required")
        self.regions = regions
        self._replicas: dict[str, dict[str, MemoryRecord]] = {r: {} for r in regions}

    def read(self, key: str, *, region: str = "us-central1") -> MemoryRecord | None:
        """Read from any internal region replica."""
        if region not in self._replicas:
            raise ValueError(f"Unknown region: {region}")
        return self._replicas[region].get(key)

    def write_direct_replica_forbidden(self, region: str) -> None:
        """Explicitly forbid split-brain client-side replica writes."""
        raise PermissionError(
            f"Direct client-side write to replica '{region}' is disallowed; commit via logical store"
        )

    def commit_cas(self, key: str, new_fact: str, *, expected_version: int) -> MemoryRecord:
        """Transactionally append/update using optimistic locking, then replicate internally."""
        primary = self._replicas[self.regions[0]]
        current = primary.get(key)
        actual_version = current.version if current else 0
        if expected_version != actual_version:
            raise OptimisticLockError(
                f"Concurrent modification on '{key}': expected v{expected_version}, found v{actual_version}"
            )

        existing_vals = list(current.values) if current else []
        if new_fact not in existing_vals:
            existing_vals.append(new_fact)

        updated = MemoryRecord(key=key, values=tuple(existing_vals), version=actual_version + 1)
        # Atomic internal replication across all configured regions
        for region in self.regions:
            self._replicas[region][key] = updated
        return updated


@dataclass(frozen=True)
class BackoffPolicy:
    """Exponential backoff configuration without sleeping during deterministic unit tests."""

    base_delay_s: float = 0.1
    factor: float = 2.0
    max_retries: int = 3

    def delay_for_attempt(self, retry_index: int) -> float:
        """Return backoff delay for zero-based retry index (0, 1, ...)."""
        return round(self.base_delay_s * (self.factor ** retry_index), 4)


@dataclass(frozen=True)
class QueuedMemoryJob:
    job_id: str
    mode: str  # online | batch
    memory_key: str
    raw_utterance: str


@dataclass(frozen=True)
class DeadLetterEntry:
    job: QueuedMemoryJob
    attempts: int
    last_error: str


ExtractorFn = Callable[[QueuedMemoryJob], str]


class MemoryQueueWorker:
    """Buffers events cleanly and executes resilient async consolidation with retries + DLQ."""

    def __init__(
        self,
        *,
        store: ReplicatedLogicalStore,
        extractor: ExtractorFn | None = None,
        backoff: BackoffPolicy | None = None,
        max_queue_size: int = 100,
    ) -> None:
        self.store = store
        self.extractor = extractor or (lambda job: job.raw_utterance.strip())
        self.backoff = backoff or BackoffPolicy()
        self.max_queue_size = max_queue_size
        self.queue: list[QueuedMemoryJob] = []
        self.dead_letter_queue: list[DeadLetterEntry] = []
        self.recorded_backoff_delays: list[float] = []
        self.cas_retries: int = 0
        self.processed_count: int = 0

    def enqueue_online(self, *, memory_key: str, utterance: str) -> QueuedMemoryJob:
        """Non-blocking real-time turn enqueue."""
        return self._enqueue("online", memory_key, utterance)

    def enqueue_batch(self, *, memory_key: str, utterances: list[str]) -> list[QueuedMemoryJob]:
        """Non-blocking historical batch enqueue."""
        return [self._enqueue("batch", memory_key, text) for text in utterances]

    def _enqueue(self, mode: str, memory_key: str, utterance: str) -> QueuedMemoryJob:
        if len(self.queue) >= self.max_queue_size:
            raise BufferError(f"Queue full ({self.max_queue_size}); throttling incoming {mode} event")
        job = QueuedMemoryJob(
            job_id=f"job-{uuid.uuid4().hex[:8]}",
            mode=mode,
            memory_key=memory_key,
            raw_utterance=utterance,
        )
        self.queue.append(job)
        return job

    def drain(self, *, batch_limit: int = 10) -> int:
        """Process up to batch_limit buffered jobs using retries, CAS merge, and DLQ fallback."""
        taken = 0
        while self.queue and taken < batch_limit:
            job = self.queue.pop(0)
            taken += 1
            self._process_one_resilient(job)
        return taken

    def _process_one_resilient(self, job: QueuedMemoryJob) -> None:
        attempts = 0
        while True:
            try:
                fact = self.extractor(job)
                self._commit_with_cas_retry(job.memory_key, fact)
                self.processed_count += 1
                return
            except TransientLLMError as exc:
                if attempts >= self.backoff.max_retries:
                    self.dead_letter_queue.append(
                        DeadLetterEntry(job=job, attempts=attempts + 1, last_error=str(exc))
                    )
                    return
                delay = self.backoff.delay_for_attempt(attempts)
                self.recorded_backoff_delays.append(delay)
                attempts += 1
            except Exception as exc:  # Permanent non-transient failure -> DLQ directly
                self.dead_letter_queue.append(
                    DeadLetterEntry(job=job, attempts=attempts + 1, last_error=str(exc))
                )
                return

    def _commit_with_cas_retry(self, key: str, fact: str) -> None:
        for attempt in range(5):
            cur = self.store.read(key)
            expected_v = cur.version if cur else 0
            try:
                self.store.commit_cas(key, fact, expected_version=expected_v)
                return
            except OptimisticLockError:
                self.cas_retries += 1
                if attempt == 4:
                    raise
