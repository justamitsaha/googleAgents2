# Spec: Testing and Evaluating Memory-Enabled Agents

## Architecture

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

## Scenarios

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
