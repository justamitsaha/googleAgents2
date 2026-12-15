"""Offline demo comparing a noisy baseline agent vs a tuned production-ready memory agent."""

from __future__ import annotations

import json
from pathlib import Path

from memory_evaluator import (
    EvalCaseInput,
    MemoryEvalSuite,
    benchmark_generation_throughput,
)


def run_demo() -> dict[str, object]:
    """Load golden dataset and benchmark baseline vs tuned memory pipelines."""
    cfg_path = Path(__file__).resolve().parent / "configs" / "golden_eval_set.json"
    dataset = json.loads(cfg_path.read_text(encoding="utf-8"))
    golden_memories: list[str] = dataset["golden_memories"]
    raw_cases = dataset["cases"]

    suite = MemoryEvalSuite()

    # Baseline: over-eager noisy extractor + missed peanut allergy + slow uncached retrieval
    baseline_report = suite.run_evaluation(
        run_label="baseline-v1",
        generated_facts=[
            "Prefers window seat",
            "Mentioned rainy Tuesday chitchat",
            "Greeting was casual",
            "Coding stack is Python",
        ],
        golden_facts=golden_memories,
        cases=[
            EvalCaseInput(
                case_id=raw_cases[0]["case_id"],
                retrieved_top_k=["Prefers window seat", "Mentioned rainy Tuesday chitchat", "Greeting was casual"],
                expected_relevant=raw_cases[0]["expected_relevant"],
                latency_ms=265.0,
                agent_answer="Booked your window seat flight with standard airline snacks.",
                required_answer_facts=raw_cases[0]["required_answer_facts"],
            ),
            EvalCaseInput(
                case_id=raw_cases[1]["case_id"],
                retrieved_top_k=["Coding stack is Python"],
                expected_relevant=raw_cases[1]["expected_relevant"],
                latency_ms=215.0,
                agent_answer="Initialized an ADK project template in Python.",
                required_answer_facts=raw_cases[1]["required_answer_facts"],
            ),
        ],
    )

    # Tuned: topic-filtered extraction + 3D retrieval + cached low latency
    tuned_report = suite.run_evaluation(
        run_label="tuned-v2",
        generated_facts=list(golden_memories),
        golden_facts=golden_memories,
        cases=[
            EvalCaseInput(
                case_id=raw_cases[0]["case_id"],
                retrieved_top_k=["Strict peanut allergy", "Prefers window seat"],
                expected_relevant=raw_cases[0]["expected_relevant"],
                latency_ms=85.0,
                agent_answer="Booked a window seat flight with a strict peanut-free meal request.",
                required_answer_facts=raw_cases[0]["required_answer_facts"],
            ),
            EvalCaseInput(
                case_id=raw_cases[1]["case_id"],
                retrieved_top_k=["Coding stack is Python"],
                expected_relevant=raw_cases[1]["expected_relevant"],
                latency_ms=62.0,
                agent_answer="Initialized an ADK starter project in Python.",
                required_answer_facts=raw_cases[1]["required_answer_facts"],
            ),
        ],
    )

    deltas = suite.compare_runs(baseline_report, tuned_report)
    throughput = benchmark_generation_throughput(items_processed=1200, elapsed_seconds=4.0)

    return {
        "baseline": {
            "f1": baseline_report.generation.f1,
            "avg_recall_at_k": baseline_report.avg_recall_at_k,
            "task_success_rate": baseline_report.task_success_rate,
            "all_within_latency_sla": baseline_report.all_within_latency_sla,
        },
        "tuned": {
            "f1": tuned_report.generation.f1,
            "avg_recall_at_k": tuned_report.avg_recall_at_k,
            "task_success_rate": tuned_report.task_success_rate,
            "all_within_latency_sla": tuned_report.all_within_latency_sla,
        },
        "improvement_deltas": deltas,
        "async_generation_events_per_sec": throughput.events_per_sec,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
