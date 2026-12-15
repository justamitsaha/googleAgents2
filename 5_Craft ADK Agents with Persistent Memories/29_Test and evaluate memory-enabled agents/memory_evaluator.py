"""Offline 3-layer evaluation harness for memory generation, retrieval SLAs, and task success."""

from __future__ import annotations

from dataclasses import dataclass, field


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


@dataclass(frozen=True)
class GenerationMetrics:
    precision: float
    recall: float
    f1: float
    matched_count: int
    spurious: tuple[str, ...]
    missed: tuple[str, ...]


@dataclass(frozen=True)
class RetrievalMetrics:
    recall_at_k: float
    latency_ms: float
    within_latency_sla: bool


@dataclass(frozen=True)
class TaskSuccessMetrics:
    passed: bool
    score: float
    missing_key_facts: tuple[str, ...]


@dataclass(frozen=True)
class ThroughputMetrics:
    items_processed: int
    elapsed_seconds: float
    events_per_sec: float


@dataclass(frozen=True)
class EvalCaseInput:
    """Actual outputs captured from one agent/memory configuration for one golden case."""

    case_id: str
    retrieved_top_k: list[str]
    expected_relevant: list[str]
    latency_ms: float
    agent_answer: str
    required_answer_facts: list[str]
    top_k: int = 3
    latency_budget_ms: float = 200.0


@dataclass(frozen=True)
class EvaluationReport:
    """Aggregated 3-layer report across generation, retrieval, task success, and SLAs."""

    run_label: str
    generation: GenerationMetrics
    avg_recall_at_k: float
    p95_latency_ms: float
    all_within_latency_sla: bool
    task_success_rate: float
    avg_task_score: float
    case_details: tuple[dict[str, object], ...] = field(default_factory=tuple)


def evaluate_generation_quality(generated_facts: list[str], golden_facts: list[str]) -> GenerationMetrics:
    """Compare generated facts against a curated golden set for Precision, Recall, and F1."""
    gen_map = {_normalize(f): f for f in generated_facts if _normalize(f)}
    gold_map = {_normalize(f): f for f in golden_facts if _normalize(f)}

    if not gen_map or not gold_map:
        return GenerationMetrics(
            precision=0.0,
            recall=0.0,
            f1=0.0,
            matched_count=0,
            spurious=tuple(gen_map.values()),
            missed=tuple(gold_map.values()),
        )

    matched_keys = set(gen_map) & set(gold_map)
    precision = len(matched_keys) / len(gen_map)
    recall = len(matched_keys) / len(gold_map)
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    spurious = tuple(gen_map[k] for k in gen_map if k not in matched_keys)
    missed = tuple(gold_map[k] for k in gold_map if k not in matched_keys)
    return GenerationMetrics(
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1=round(f1, 4),
        matched_count=len(matched_keys),
        spurious=spurious,
        missed=missed,
    )


def evaluate_retrieval_performance(
    retrieved_results: list[str],
    expected_relevant: list[str],
    *,
    latency_ms: float,
    k: int = 3,
    latency_budget_ms: float = 200.0,
) -> RetrievalMetrics:
    """Measure Recall@K over top-K retrieved items and check hot-path latency SLA."""
    expected_norm = {_normalize(item) for item in expected_relevant if _normalize(item)}
    if not expected_norm or k < 1:
        return RetrievalMetrics(
            recall_at_k=0.0,
            latency_ms=latency_ms,
            within_latency_sla=latency_ms <= latency_budget_ms,
        )
    top_k_norm = {_normalize(item) for item in retrieved_results[:k]}
    hits = len(expected_norm & top_k_norm)
    recall_k = hits / len(expected_norm)
    return RetrievalMetrics(
        recall_at_k=round(recall_k, 4),
        latency_ms=latency_ms,
        within_latency_sla=latency_ms <= latency_budget_ms,
    )


def evaluate_task_success(agent_answer: str, required_facts: list[str]) -> TaskSuccessMetrics:
    """Deterministic judge verifying downstream answer reflects expected remembered facts."""
    if not required_facts:
        return TaskSuccessMetrics(passed=True, score=1.0, missing_key_facts=())
    norm_answer = _normalize(agent_answer)
    missing = tuple(fact for fact in required_facts if _normalize(fact) not in norm_answer)
    matched = len(required_facts) - len(missing)
    score = matched / len(required_facts)
    return TaskSuccessMetrics(
        passed=len(missing) == 0,
        score=round(score, 4),
        missing_key_facts=missing,
    )


def benchmark_generation_throughput(items_processed: int, elapsed_seconds: float) -> ThroughputMetrics:
    """Calculate background generation/consolidation throughput in events/sec."""
    if elapsed_seconds <= 0:
        raise ValueError("elapsed_seconds must be > 0")
    return ThroughputMetrics(
        items_processed=items_processed,
        elapsed_seconds=elapsed_seconds,
        events_per_sec=round(items_processed / elapsed_seconds, 2),
    )


class MemoryEvalSuite:
    """Runs the 3-layer evaluation suite and computes tuning iteration deltas."""

    def run_evaluation(
        self,
        *,
        run_label: str,
        generated_facts: list[str],
        golden_facts: list[str],
        cases: list[EvalCaseInput],
    ) -> EvaluationReport:
        gen_metrics = evaluate_generation_quality(generated_facts, golden_facts)
        ret_scores: list[float] = []
        latencies: list[float] = []
        slas: list[bool] = []
        task_passes: list[bool] = []
        task_scores: list[float] = []
        details: list[dict[str, object]] = []

        for case in cases:
            ret = evaluate_retrieval_performance(
                case.retrieved_top_k,
                case.expected_relevant,
                latency_ms=case.latency_ms,
                k=case.top_k,
                latency_budget_ms=case.latency_budget_ms,
            )
            task = evaluate_task_success(case.agent_answer, case.required_answer_facts)
            ret_scores.append(ret.recall_at_k)
            latencies.append(ret.latency_ms)
            slas.append(ret.within_latency_sla)
            task_passes.append(task.passed)
            task_scores.append(task.score)
            details.append(
                {
                    "case_id": case.case_id,
                    "recall_at_k": ret.recall_at_k,
                    "latency_ms": ret.latency_ms,
                    "within_latency_sla": ret.within_latency_sla,
                    "task_passed": task.passed,
                    "task_score": task.score,
                }
            )

        sorted_lat = sorted(latencies)
        p95_idx = min(len(sorted_lat) - 1, max(0, int(0.95 * (len(sorted_lat) - 1)))) if sorted_lat else 0
        count = max(1, len(cases))

        return EvaluationReport(
            run_label=run_label,
            generation=gen_metrics,
            avg_recall_at_k=round(sum(ret_scores) / count, 4) if cases else 0.0,
            p95_latency_ms=sorted_lat[p95_idx] if sorted_lat else 0.0,
            all_within_latency_sla=all(slas) if cases else True,
            task_success_rate=round(sum(1 for p in task_passes if p) / count, 4) if cases else 0.0,
            avg_task_score=round(sum(task_scores) / count, 4) if cases else 0.0,
            case_details=tuple(details),
        )

    @staticmethod
    def compare_runs(baseline: EvaluationReport, tuned: EvaluationReport) -> dict[str, float]:
        """Quantify continuous improvement deltas between baseline and tuned runs."""
        return {
            "precision_delta": round(tuned.generation.precision - baseline.generation.precision, 4),
            "recall_delta": round(tuned.generation.recall - baseline.generation.recall, 4),
            "f1_delta": round(tuned.generation.f1 - baseline.generation.f1, 4),
            "recall_at_k_delta": round(tuned.avg_recall_at_k - baseline.avg_recall_at_k, 4),
            "task_success_delta": round(tuned.task_success_rate - baseline.task_success_rate, 4),
            "p95_latency_delta_ms": round(tuned.p95_latency_ms - baseline.p95_latency_ms, 2),
        }
