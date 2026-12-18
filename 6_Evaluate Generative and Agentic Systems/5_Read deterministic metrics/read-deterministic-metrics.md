# Reading Deterministic Metrics: Operational Telemetry, Rule Checks, and the Similarity Trap

## Purpose of This Document

Before invoking slower, nondeterministic LLM-as-a-judge autoraters, agentic systems need fast, repeatable, zero-LLM-cost evaluation signals that catch latency spikes, runaway tool loops, spend regressions, schema violations, and PII leaks automatically. This guide explains **why** and **how** to separate deterministic evaluation into three distinct layers—**operational telemetry**, **deterministic correctness checks**, and **overlap similarity metrics**—and why overlap metrics (`BLEU`, `ROUGE`) must never be mistaken for semantic release gates due to the **single ground truth trap**.

## What This Document Covers

1. **Operational Telemetry for Generative & Agentic Systems:** Tracking `TTFT`, `TTLT`, multi-modal and external tool costs, token bloat, tool-call loops, p90 tool pruning, host APM, and user-interaction signals.
2. **Deterministic Correctness Checks:** Applying six objective, bit-for-bit repeatable validations (`EM`, numeric error, JSON schema, regex, language heuristics, and sandboxed code execution) where a single oracle or strict spec exists.
3. **Similarity Metrics & the Single Ground Truth Trap:** Understanding `BLEU`, `ROUGE`, `METEOR`, and `BERTScore`, why keyword stuffing beats accurate paraphrasing against one reference, and tradeoffs across all three metric families.
4. **Architecture & End-to-End Walkthrough:** Mapping concepts onto [`specs/deterministic-metrics.md`](specs/deterministic-metrics.md), [`deterministic_metrics.py`](deterministic_metrics.py), [`deterministic_metrics_demo.py`](deterministic_metrics_demo.py), and [`tests/test_deterministic_metrics.py`](tests/test_deterministic_metrics.py).
5. **Local Verification:** Running the offline `unittest` suite and JSON demo script.
6. **Applying These Principles From Scratch in Any New Project:** Concrete adoption steps for any new agent or LLM project.

---

## 1. Operational Telemetry for Generative & Agentic Systems

Operational telemetry measures **runtime execution behavior** (speed, cost, and reliability)—not semantic answer quality—with near-zero overhead for CI gates and production alerting. Because telemetry requires no reference answers or judge models, it runs continuously on every turn.

### GenAI & Agentic Telemetry

- **Latency (`TTFT` and `TTLT`):**
  - **TTFT (Time to First Token):** Measures perceived responsiveness when streaming begins.
  - **TTLT (Time to Last Token):** Measures full completion duration, tracked both per component and end-to-end across sequential agent steps.
- **Cost:** Track LLM spend separately by modality (`text`, `image`, `audio`, `video`) alongside external vector-database, SQL database, and third-party API costs so multimodal or downstream spikes are immediately attributable.
- **Token Count:** Monitor prompt tokens versus completion tokens across turns to catch context bloat before it inflates both latency and cost.
- **Tool Telemetry:**
  - **Tool invocations per turn:** Sudden spikes expose infinite tool-call loops.
  - **Reliability rates:** Separate successful calls from timeouts, crashes, and validation errors.
  - **Downstream performance:** Record database query latency and external HTTP status codes.

### Conventional APM & User-Interaction Telemetry

- **Host CPU/RAM & p90 Tool Pruning:** Model inference is not always the bottleneck—high host CPU or RAM exposes code-sandbox congestion independent of LLM speed. Comparing tool presence in slow **p90** requests against actual task contribution lets you prune expensive, slow tools that yield minimal task value.
- **Interaction Signals:** Session length (turns), inter-turn delay (a proxy for user confusion or cognitive load), text-vs-multimodal ratio, and geo/device/network profiles explain behavioral regressions that server-side logs alone miss.

---

## 2. Deterministic Correctness Checks

When an output has a **single oracle** or a **strict programmatic contract**, deterministic correctness checks deliver 100% precise, bit-for-bit repeatable binary or numeric pass/fail results at virtually zero cost. (Conversely, they fail on open-ended prose where many phrasings are equally valid.)

1. **Exact Match (`EM`):** Returns `1` or `0` after optional whitespace and case normalization—ideal for classification labels and discrete routing decisions.
2. **Absolute & Percentage Error:** Measures numeric distance against a target (for example, predicting `\$14.00` against a `\$14.50` target yields a `\$0.50` absolute error), with optional tolerance thresholds.
3. **Schema Compliance:** Verifies required JSON keys and strict data types (`refund_amount: float`, `eligible: bool`). In Python, strict validators must explicitly reject `bool` values (`True`/`False`) for `int`/`float` fields because `bool` subclasses `int`.
4. **Regex Validation:** Enforces required structure (such as email formatting) while blocking forbidden patterns (such as leaked payment card numbers).
5. **Heuristic Language Validation:** Uses lightweight function-word matching (for example, Spanish `"es"` vs. English `"en"`) to verify response language without invoking another model.
6. **Execution Correctness:** Compiles and executes generated code in a restricted sandbox against automated unit test cases (`(args, expected)`).

---

## 3. Similarity Metrics & the Single Ground Truth Trap

Surface and embedding similarity metrics sit between rigid rule checks and full LLM judges—fast, repeatable, and requiring no runtime LLM—yet they carry a major blind spot:

- **BLEU:** Measures clipped n-gram **precision** (penalizes valid synonyms not in the reference).
- **ROUGE:** Measures n-gram **recall** (commonly used for extractive summaries).
- **METEOR:** Combines precision and recall with stemming and synonym matching.
- **BERTScore:** Compares contextual embeddings, yet remains anchored to the chosen reference(s).

### The Single Ground Truth Trap

Evaluating open-ended text against a single reference string rewards lexical overlap rather than meaning:

- **Reference:** `"Customer requested a refund for a damaged shirt. Refund approved."`
- **Output A (accurate paraphrase):** `"A shirt was damaged, so the user asked for a refund, which we granted."`
- **Output B (keyword-stuffed gibberish):** `"Refund approved shirt damaged customer shirt refund shirt."`

Because Output B repeats exact reference words while Output A uses valid synonyms (`"user"`, `"asked"`, `"granted"`), unigram overlap scores **Output B higher than Output A** (`bleu1`: `0.75` vs. `0.4286`; `rouge1_f1`: `0.6667` vs. `0.5`, with both tying at `rouge1_recall`: `0.6`). Similarity metrics therefore work best as **diagnostic regression baselines**—not standalone quality gates for paraphrased prose.

### Summary Tradeoffs

| Category | Best Use Cases | Key Strengths | Weaknesses |
| :--- | :--- | :--- | :--- |
| **Operational Telemetry** | Latency/cost guardrails, tool loops | Real-time, free/low-cost | No output quality signal |
| **Deterministic Correctness** | Labels, JSON, regex, math, SQL/code | 100% precise binary pass/fail, fast | Fails on open-ended generation |
| **Similarity** | Translation, regression sanity baselines | Fast, repeatable, no runtime LLM | Penalizes paraphrasing; ground-truth trap |

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Run["Agent Execution Trace & Output"] --> Tel["Operational Telemetry\nTTFT / TTLT / Cost / Tool Loops / p90"]
    Run --> Det["Deterministic Correctness Checks\nEM / AbsError / Schema / Regex / Lang / CodeExec"]
    Run --> Sim["Overlap Similarity\nBLEU-1 Precision / ROUGE-1 Recall"]

    Tel & Det --> Gate{"CI / Prod Gate"}
    Sim -->|"Diagnostic Only"| Trap["Warn: Single Ground Truth Trap\nParaphrase Penalty & Stuffing Bias"]
```

Follow how each file in this lesson implements the architecture:

1. **Specification ([`specs/deterministic-metrics.md`](specs/deterministic-metrics.md)):** Defines the SDD rationale, Mermaid architecture, pinned Python `>=3.11` zero-dependency runtime, exact component contracts and invariants, and five Gherkin acceptance scenarios.
2. **Core Evaluation Module ([`deterministic_metrics.py`](deterministic_metrics.py)):**
   - `ToolInvocationTrace` and `TurnTelemetry` capture per-turn `ttft_ms`, `ttlt_ms`, token counts, `modality`, `llm_cost_usd`, `inter_turn_delay_s`, `host_cpu_pct`, and nested tool calls.
   - `TelemetryAnalyzer.aggregate()` computes `avg_ttft_ms`, `p90_ttlt_ms`, `total_tokens`, `total_cost_usd`, `cost_by_modality_usd`, `external_tool_cost_usd`, `tool_success_rate`, `loop_detected_turns` (`len(turn.tool_calls) >= tool_loop_threshold`), and `prunable_tools` (`slow_share >= 0.80` and `useful_share <= 0.15`).
   - Implements all six deterministic checks: `exact_match()`, `absolute_error()`, `validate_json_schema()`, `regex_check()`, `heuristic_language()`, and `execute_python_function_check()`.
   - Implements `bleu1_precision()`, `rouge1_recall()`, and `rouge1_f1()` using clipped unigram counts over lowercase `[a-z0-9']+` tokens.
3. **Offline Demo ([`deterministic_metrics_demo.py`](deterministic_metrics_demo.py)):** Runs `run_demo()` over 10 synthetic turns (`t-1` through `t-10`), all six deterministic checks, and the Output A vs. Output B single ground truth trap, printing structured JSON.
4. **Automated Tests ([`tests/test_deterministic_metrics.py`](tests/test_deterministic_metrics.py)):** `DeterministicMetricsTests` maps 1-to-1 to the Gherkin scenarios—covering telemetry/loop/pruning aggregation, all six deterministic checks, the single ground truth trap, combined SLA + schema release gating, repeatability, and `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run both the offline unit tests and the JSON demo directly inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python deterministic_metrics_demo.py
```

Observed verification behavior:
- All 6 tests in `DeterministicMetricsTests` pass (`OK`).
- `deterministic_metrics_demo.py` prints JSON confirming:
  - `loop_turns: ["t-10"]` and `prunable_slow_tools: ["legacy_crm_enricher"]`
  - All six deterministic checks pass (`exact_match: 1`, `refund_abs_error: 0.5`, `schema_valid: true`, `regex_passed: true`, `detected_lang: "es"`, `code_exec_passed: true`)
  - `single_ground_truth_trap`: `gibberish_beat_paraphrase_bleu1: true` (`0.75` vs. `0.4286`) and `gibberish_beat_paraphrase_f1: true` (`0.6667` vs. `0.5`).

---

## 6. Applying These Principles From Scratch in Any New Project

1. **Instrument Turn-Level Telemetry First:** Log `ttft_ms`, `ttlt_ms`, prompt/completion tokens, modality-tagged LLM spend, and per-tool latency, cost, success, and task contribution from day one.
2. **Automate Loop & p90 Bloat Alerts:** Flag any turn exceeding your tool-call threshold (`tool_loop_threshold`) and periodically audit tools that dominate p90 latency while contributing little to task success.
3. **Gate Deterministic Contracts Before Calling LLM Judges:** Run exact match, numeric tolerance, strict JSON schema (guarding `bool` vs. `int`/`float`), regex PII filters, language checks, and sandboxed code tests as fast, deterministic CI gates.
4. **Combine Operational SLAs with Correctness Gates:** Require *both* latency/cost SLAs (such as `p90_ttlt_ms <= budget`) *and* deterministic schema/regex validity to pass before releasing.
5. **Treat Single-Reference Overlap as Diagnostic Only:** Use `BLEU` / `ROUGE` only for quick sanity baselines on constrained outputs—never as the sole quality gate for paraphrased or open-ended prose.
