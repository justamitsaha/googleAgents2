"""Unit tests mapped 1-to-1 to specs/memory-architectural-pillars.md Gherkin scenarios."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pillars_demo import run_demo  # noqa: E402
from resilient_memory_architecture import (  # noqa: E402
    BackoffPolicy,
    MemoryQueueWorker,
    OptimisticLockError,
    QueuedMemoryJob,
    ReplicatedLogicalStore,
    TransientLLMError,
)


class ResilientMemoryArchitectureTests(unittest.TestCase):
    """Offline tests covering decoupling, optimistic locking, backoff/DLQ, throttling, and replication."""

    def test_scenario_non_blocking_online_and_batch_enqueue(self) -> None:
        store = ReplicatedLogicalStore()

        def failing_extractor(_job: QueuedMemoryJob) -> str:
            raise TransientLLMError("Downstream down")

        worker = MemoryQueueWorker(store=store, extractor=failing_extractor)
        j1 = worker.enqueue_online(memory_key="u1", utterance="Current chat preference")
        j2 = worker.enqueue_batch(memory_key="u1", utterances=["Old chat 1", "Old chat 2"])

        self.assertEqual(j1.mode, "online")
        self.assertEqual([j.mode for j in j2], ["batch", "batch"])
        # Downstream outage does NOT throw during enqueue; all 3 buffered safely
        self.assertEqual(len(worker.queue), 3)

    def test_scenario_optimistic_locking_catches_race_and_recovers(self) -> None:
        store = ReplicatedLogicalStore()
        rec_v1 = store.commit_cas("u1:seat", "Window seat", expected_version=0)
        self.assertEqual(rec_v1.version, 1)

        with self.assertRaises(OptimisticLockError):
            store.commit_cas("u1:seat", "Aisle seat", expected_version=0)

        rec_v2 = store.commit_cas("u1:seat", "Quiet zone", expected_version=rec_v1.version)
        self.assertEqual(rec_v2.version, 2)
        self.assertEqual(rec_v2.values, ("Window seat", "Quiet zone"))

    def test_scenario_exponential_backoff_and_dead_letter_queue(self) -> None:
        store = ReplicatedLogicalStore()
        seen: dict[str, int] = {}

        def flaky(job: QueuedMemoryJob) -> str:
            seen[job.raw_utterance] = seen.get(job.raw_utterance, 0) + 1
            if job.raw_utterance == "recoverable" and seen[job.raw_utterance] <= 2:
                raise TransientLLMError("429 rate limit")
            if job.raw_utterance == "permanent":
                raise TransientLLMError("503 unreachable")
            return job.raw_utterance

        worker = MemoryQueueWorker(
            store=store,
            extractor=flaky,
            backoff=BackoffPolicy(base_delay_s=0.1, factor=2.0, max_retries=2),
        )
        worker.enqueue_online(memory_key="k1", utterance="recoverable")
        worker.enqueue_online(memory_key="k2", utterance="permanent")
        worker.drain(batch_limit=10)

        self.assertEqual(store.read("k1").values, ("recoverable",))
        self.assertIsNone(store.read("k2"))
        self.assertEqual(worker.recorded_backoff_delays, [0.1, 0.2, 0.1, 0.2])
        self.assertEqual(len(worker.dead_letter_queue), 1)
        self.assertEqual(worker.dead_letter_queue[0].job.raw_utterance, "permanent")
        self.assertEqual(worker.dead_letter_queue[0].attempts, 3)

    def test_scenario_queue_backpressure_and_throttled_drain(self) -> None:
        store = ReplicatedLogicalStore()
        worker = MemoryQueueWorker(store=store, max_queue_size=4)
        for idx in range(4):
            worker.enqueue_online(memory_key="k", utterance=f"msg-{idx}")

        with self.assertRaises(BufferError):
            worker.enqueue_online(memory_key="k", utterance="overflow")

        drained = worker.drain(batch_limit=2)
        self.assertEqual(drained, 2)
        self.assertEqual(len(worker.queue), 2)

    def test_scenario_internal_multi_region_consistency_and_no_direct_replica_write(self) -> None:
        regions = ("us-central1", "europe-west1", "asia-northeast1")
        store = ReplicatedLogicalStore(regions=regions)
        committed = store.commit_cas("u1:stack", "ADK + Python", expected_version=0)

        for reg in regions:
            self.assertEqual(store.read("u1:stack", region=reg), committed)

        with self.assertRaises(PermissionError):
            store.write_direct_replica_forbidden("europe-west1")

    def test_demo_runs_cleanly(self) -> None:
        summary = run_demo()
        self.assertTrue(summary["stale_optimistic_lock_detected"])
        self.assertEqual(summary["processed_success_count"], 2)
        self.assertEqual(summary["dlq_count"], 1)
        self.assertTrue(summary["all_regions_identical_version"])


if __name__ == "__main__":
    unittest.main()
