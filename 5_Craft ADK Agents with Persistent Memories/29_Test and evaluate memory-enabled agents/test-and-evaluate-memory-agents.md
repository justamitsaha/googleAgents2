# Testing and Evaluating Memory-Enabled Agents

## Purpose of This Document

Deploying persistent agent memory without structured metrics leaves you flying blind: an overly eager extractor fills storage with noisy small talk, retrieval can drop a critical allergy outside `top_k`, or uncached lookups can stall every live turn. This guide explains the **three-layer memory evaluation model** against a curated **golden dataset** (`Generation Quality`, `Retrieval Performance`, and `End-to-End Task Success`), plus how to drive continuous tuning through a **Build–Evaluate–Deploy–Monitor loop** gated by hot-path latency and background throughput SLAs.

## What This Document Covers

1. **The Three Layers of Memory Evaluation:** Precision/Recall/F1 for generation, `Recall@K` + latency for retrieval, and downstream judge verification for task success.
2. **Continuous Improvement & Production SLAs:** Measuring baseline vs. tuned metric deltas (`compare_runs`) alongside `< 200 ms` hot-path latency and async throughput gates.
3. **Architecture & End-to-End Walkthrough:** Mapping concepts onto [`configs/golden_eval_set.json`](configs/golden_eval_set.json), [`memory_evaluator.py`](memory_evaluator.py), [`eval_suite_demo.py`](eval_suite_demo.py), [`specs/memory-evaluation.md`](specs/memory-evaluation.md), and [`tests/test_memory_evaluator.py`](tests/test_memory_evaluator.py).
4. **Local Verification:** Running the offline `unittest` suite and baseline-vs-tuned demo.
5. **Applying These Principles From Scratch:** Setting up golden eval sets, SLA gates, and regression comparisons in any new agent project.

---

## 1. Three-Layer Evaluation Framework (Golden Set)

Rather than grading only final chat phrasing, evaluate each stage of your memory pipeline independently against a curated [`configs/golden_eval_set.json`](configs/golden_eval_set.json):

| Layer | Question Answered | Metrics Measured | What Failure Signals |
| :--- | :--- | :--- | :--- |
| **Layer 1: Generation Quality** | *"Did it remember the right things?"* | **Precision**, **Recall**, and **F1** ($2PR / (P + R)$) | Low precision = noisy chitchat pollution; low recall = missed critical facts (`Strict peanut allergy`). |
| **Layer 2: Retrieval Performance** | *"Can it find them in time?"* | **`Recall@K`** + **Latency** (`ms`) | Missing target memories in top `K` results, or exceeding the hot-path latency budget (`<= 200 ms`). |
| **Layer 3: End-to-End Task Success** | *"Did memory actually improve outcomes?"* | Downstream answer check / LLM **judge** vs. `golden_answer` | Retrieved context was ignored, overridden, or lacked required facts in the final answer. |

Separating these layers stops teams from guessing *why* an end-to-end prompt failed—you immediately see whether extraction missed the fact, retrieval failed to rank it into `top_k`, or final reasoning ignored it.

---

## 2. Continuous Improvement & Production SLAs

Evaluation is an engineering loop rather than a one-time checkbox:

1. **Build–Evaluate–Deploy–Monitor:** Capture a quantitative **baseline** (`baseline-v1`), inspect missed/spurious facts and slow cases, refine topic filters, 3D ranking, or caching, and run **`compare_runs()`** on `tuned-v2` to prove improvements in F1, `Recall@K`, task success, and `p95_latency_ms`.
2. **Hot-path retrieval SLA:** Because memory search runs inline on user turns, enforce strict latency ceilings (such as `<= 200 ms` per lookup).
3. **Async generation & consolidation throughput:** Extraction and consolidation run off the request path, yet pipeline throughput (`events/sec`) must keep up with peak traffic so background queues never grow unboundedly.

---

## 3. Architecture & End-to-End Walkthrough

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

Examine each file in this lesson directory:

1. **Golden Eval Dataset ([`configs/golden_eval_set.json`](configs/golden_eval_set.json)):** Defines 3 golden memories (`"Prefers window seat"`, `"Strict peanut allergy"`, `"Coding stack is Python"`) and two multi-fact test cases (`flight_booking` and `agent_setup`) with `top_k: 3` and `latency_budget_ms: 200.0`.
2. **Specification ([`specs/memory-evaluation.md`](specs/memory-evaluation.md)):** Defines SDD rationale, Mermaid evaluation flow, pinned SLA defaults, function contracts, and five Gherkin acceptance scenarios.
3. **Evaluation Harness ([`memory_evaluator.py`](memory_evaluator.py)):**
   - `evaluate_generation_quality()` calculates normalized Precision, Recall, F1, `spurious`, and `missed` facts while safely returning `0.0` on empty lists without `ZeroDivisionError`.
   - `evaluate_retrieval_performance()` scores `Recall@K` over `retrieved[:k]` and enforces `latency_ms <= latency_budget_ms`.
   - `evaluate_task_success()` checks whether final answers satisfy all `required_answer_facts`.
   - `benchmark_generation_throughput()` calculates `events_per_sec` (`items_processed / elapsed_seconds`).
   - `MemoryEvalSuite` aggregates `p95_latency_ms`, `all_within_latency_sla`, `task_success_rate`, and `compare_runs(baseline, tuned)` improvement deltas.
4. **Comparison Demo ([`eval_suite_demo.py`](eval_suite_demo.py)):** Evaluates a noisy, slow `baseline-v1` (`f1: 0.5714`, `avg_recall_at_k: 0.75`, `all_within_latency_sla: false`) against a tuned `tuned-v2` (`f1: 1.0`, `avg_recall_at_k: 1.0`, `task_success_rate: 1.0`, `all_within_latency_sla: true`), printing positive metric deltas (`p95_latency_delta_ms: -153.0`) and `300.0` events/sec throughput.
5. **Automated Tests ([`tests/test_memory_evaluator.py`](tests/test_memory_evaluator.py)):** `MemoryEvaluatorTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 4. Local Verification

Run the offline unit test suite and evaluation comparison demo from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python eval_suite_demo.py
```

Expected verification behavior:
- All 6 tests in `MemoryEvaluatorTests` pass (`OK`).
- `eval_suite_demo.py` prints JSON confirming:
  - `baseline`: `f1: 0.5714`, `avg_recall_at_k: 0.75`, `task_success_rate: 0.5`, `all_within_latency_sla: false`
  - `tuned`: `f1: 1.0`, `avg_recall_at_k: 1.0`, `task_success_rate: 1.0`, `all_within_latency_sla: true`
  - `improvement_deltas`: positive F1 (`+0.4286`), `Recall@K` (`+0.25`), task success (`+0.5`), and P95 latency reduction (`-153.0 ms`)
  - `async_generation_events_per_sec: 300.0`.

---

## 5. Applying These Principles From Scratch in Any New Project

To establish measurable memory quality and SLA discipline in any new project:

1. **Check In a Golden Set Alongside Code:** Maintain `configs/golden_eval_set.json` containing ideal extracted facts, critical safety facts, queries, `top_k`, and expected answers under version control.
2. **Score All Three Layers Separately:** Track extraction Precision/Recall/F1, retrieval `Recall@K` + latency, and downstream task success so regressions pinpoint the exact failing layer.
3. **Treat `<= 200 ms` Hot-Path Latency as a Release Gate:** Fail builds or rollout checks whenever P95 inline retrieval exceeds your latency budget.
4. **Always Diff Against a Named Baseline:** Save baseline metrics before prompt, topic, or ranking tweaks and require positive metric deltas in `compare_runs()` before promoting changes.
5. **Measure Background Ingestion Throughput:** Benchmark extraction/consolidation events per second on realistic payload sizes so background queues never back up under peak traffic.
