# Spec: Testing and Evaluating Memory-Enabled Agents

## 1. Background ("Why")

Tuning a memory-enabled agent by eyeballing chat transcripts misses silent regressions: an extractor may hoard noisy small talk (tanking Precision), miss a peanut allergy (tanking Recall and Task Success), or blow past user latency budgets on every turn.

This specification enforces a three-layer evaluation harness anchored to a golden dataset (`configs/golden_eval_set.json`) and concrete production SLAs:
- **Layer 1 (Generation Quality):** Precision, Recall, and F1 verify both noise rejection and critical fact capture without dividing by zero on empty sets.
- **Layer 2 (Retrieval Performance + SLA Gate):** `Recall@K` confirms top-`K` ranking quality while `within_latency_sla` checks `latency_ms <= latency_budget_ms` (`200.0 ms` default).
- **Layer 3 (End-to-End Task Success) + Iteration Deltas:** Compares memory-less vs. memory-enabled task outcomes and quantifies `compare_runs()` deltas + async generation throughput (`events_per_sec`) before shipping.

## 2. Visual Architecture

```mermaid
flowchart LR
    Golden[(Golden Dataset\nIdeal Memories + Queries + Answers)] --> Eval
    subgraph Eval[3-Layer Evaluation Harness]
        L1[1. Generation Quality\nPrecision / Recall / F1]
        L2[2. Retrieval Performance\nRecall@K + Latency < 200ms]
        L3[3. End-to-End Judge\nAnswer vs Golden Answer]
    end
    Eval --> Compare[Baseline vs Tuned Delta]
    Throughput[Async Generation Throughput] --> Gate{Production SLA Gate}
    Eval & Compare --> Gate
    Gate -->|Fail: tune prompts/ranking| Build[Refine & Re-evaluate]
    Gate -->|Pass| Deploy[Deploy & Monitor]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `json`, `pathlib`, `unittest`)
- **Golden Dataset Asset:** `configs/golden_eval_set.json` (`golden_memories` + `cases`)
- **Default Production SLA Thresholds:** `top_k=3`, `latency_budget_ms=200.0` (`p95_latency_ms <= 200.0` gate)

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `evaluate_generation_quality()` | Layer 1 Precision/Recall/F1 scorer | Case-insensitive whitespace-normalized set match; returns `0.0` metrics cleanly on empty generated/golden inputs |
| `evaluate_retrieval_performance()` | Layer 2 `Recall@K` & latency gate | Computes `hits / len(expected)` over `retrieved[:k]`; sets `within_latency_sla = (latency_ms <= latency_budget_ms)` |
| `evaluate_task_success()` | Layer 3 answer completeness judge | Checks all `required_answer_facts` appear in answer; reports `passed`, `score`, `missing_key_facts` |
| `benchmark_generation_throughput()` | Background capacity benchmark | Computes `items_processed / elapsed_seconds`; raises `ValueError` if `elapsed_seconds <= 0` |
| `MemoryEvalSuite` | Aggregator & run comparator | Produces `EvaluationReport` (`p95_latency_ms`, `all_within_latency_sla`, `task_success_rate`) and `compare_runs()` metric deltas |

**Metric & Boundary Guarantees:**
1. Empty `generated_facts` or `golden_facts` returns `0.0` for Precision, Recall, and F1 without raising `ZeroDivisionError`.
2. Empty `expected_relevant` or `k < 1` returns `recall_at_k = 0.0` cleanly while still recording `within_latency_sla`.
3. `within_latency_sla` treats `<= latency_budget_ms` as passing and strictly rejects `> latency_budget_ms` (e.g., `280ms > 200ms` -> `False`).

## 5. Gherkin Scenarios

```gherkin
Feature: Three-Layer Memory Evaluation and Production Readiness

  Scenario: Computing Precision, Recall, and F1 against a golden memory set
    Given golden expected facts ["Prefers window seat", "Peanut allergy", "Coding stack is Python"]
    When an over-eager generator emits 2 correct facts and 2 noisy false positives
    Then Precision equals 0.5, Recall equals 0.6667, and F1 equals harmonic mean 0.5714

  Scenario: Measuring Recall@K and enforcing hot-path latency budget
    Given expected target facts for a query, top-K retrieved results, and measured latency
    When expected facts appear in top-K within 120ms against a 200ms budget
    Then Recall@K reflects exact hit ratio and within_latency_sla is True
    When measured latency reaches 280ms
    Then within_latency_sla is False

  Scenario: Scoring end-to-end task success against golden answers
    Given a user query requiring two remembered facts to satisfy the golden answer
    When a memory-less baseline omits both facts while a memory-enabled run satisfies all facts
    Then baseline task_success is False and memory-enabled task_success is True with score 1.0

  Scenario: Comparing baseline vs tuned evaluation runs plus background throughput
    Given a noisy baseline evaluation report and an improved tuned evaluation report
    When compare_runs calculates metric deltas and measures throughput on async items
    Then positive F1, Recall@K, and task success deltas confirm measurable improvement
    And background throughput reports events processed per second cleanly

  Scenario: Safely handling empty generated or empty golden inputs without ZeroDivisionError
    Given an empty generated list or empty golden fact list
    When evaluate_generation_quality and evaluate_retrieval_performance execute
    Then Precision, Recall, F1, and Recall@K return 0.0 cleanly
```
