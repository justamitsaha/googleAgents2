"""Offline demo exercising decoupling, optimistic locking, exponential backoff + DLQ, and replication."""

from __future__ import annotations

import json

from resilient_memory_architecture import (
    BackoffPolicy,
    MemoryQueueWorker,
    OptimisticLockError,
    QueuedMemoryJob,
    ReplicatedLogicalStore,
    TransientLLMError,
)


def run_demo() -> dict[str, object]:
    """Demonstrate all three enterprise memory architecture pillars."""
    store = ReplicatedLogicalStore(regions=("us-central1", "europe-west1", "asia-northeast1"))
    attempt_counts: dict[str, int] = {}

    def flaky_extractor(job: QueuedMemoryJob) -> str:
        attempt_counts[job.raw_utterance] = attempt_counts.get(job.raw_utterance, 0) + 1
        count = attempt_counts[job.raw_utterance]
        if "transient" in job.raw_utterance and count <= 2:
            raise TransientLLMError(f"Simulated rate-limit on try {count}")
        if "poison" in job.raw_utterance:
            raise TransientLLMError("Permanent upstream schema outage")
        return f"Extracted: {job.raw_utterance}"

    worker = MemoryQueueWorker(
        store=store,
        extractor=flaky_extractor,
        backoff=BackoffPolicy(base_delay_s=0.1, factor=2.0, max_retries=2),
        max_queue_size=10,
    )

    # 1. Non-blocking online + offline batch ingestion
    worker.enqueue_online(memory_key="u1:prefs", utterance="transient: prefers window seat")
    worker.enqueue_batch(memory_key="u1:prefs", utterances=["batch history: dark mode", "poison message"])

    # 2. Simulate concurrent CAS race detection & safe retry
    store.commit_cas("u1:prefs", "CRM baseline", expected_version=0)
    try:
        store.commit_cas("u1:prefs", "stale race write", expected_version=0)
        stale_failed = False
    except OptimisticLockError:
        stale_failed = True

    # Drain buffered queue cleanly with backoff + DLQ isolation
    worker.drain(batch_limit=10)

    # 3. Verify identical multi-region replica consistency
    us_rec = store.read("u1:prefs", region="us-central1")
    eu_rec = store.read("u1:prefs", region="europe-west1")
    ap_rec = store.read("u1:prefs", region="asia-northeast1")

    return {
        "stale_optimistic_lock_detected": stale_failed,
        "recorded_backoff_delays_s": worker.recorded_backoff_delays,
        "processed_success_count": worker.processed_count,
        "dlq_count": len(worker.dead_letter_queue),
        "dlq_last_error": worker.dead_letter_queue[0].last_error,
        "all_regions_identical_version": len({us_rec.version, eu_rec.version, ap_rec.version}) == 1,
        "replicated_facts": list(eu_rec.values),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
