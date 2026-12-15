# Deterministic Checks, Similarity Metrics & Ground-Truth Trap

## 1. Deterministic Correctness Checks
Objective binary/numeric validation when outputs have a single oracle or strict spec (fails on open-ended prose):
- **Exact Match (EM)**: `1` or `0` after whitespace/case normalization (classification labels).
- **Absolute / Percentage Error**: Numeric distance against target (e.g., `$14.00` vs `$14.50` -> `$0.50` error).
- **Schema compliance**: JSON key presence & strict data types (`refund_amount: float`, `eligible: bool`).
- **Regex validation**: Format enforcement (emails) or PII leak blocking (card numbers).
- **Heuristic language validation**: Lightweight language detection (e.g., Spanish check).
- **Execution correctness**: Compile/run generated code against automated unit tests.

## 2. Similarity Metrics & the Single Ground Truth Trap
- **BLEU**: n-gram precision (penalizes valid synonyms).
- **ROUGE**: n-gram recall (common for extractive summaries).
- **METEOR**: Precision/recall + stemming & synonyms.
- **BERTScore**: Contextual embedding similarity (still anchored to one reference).
- **Single ground truth trap**: Against `"Customer requested a refund for a damaged shirt. Refund approved."`, valid paraphrase `"A shirt was damaged, so the user asked for a refund, which we granted."` scores lower than keyword-stuffed gibberish `"Refund approved shirt damaged customer shirt refund shirt."`.

## 3. Summary Tradeoffs
| Category | Best Use Cases | Key Strengths | Weaknesses |
|---|---|---|---|
| **Operational Telemetry** | Latency/cost guardrails, tool loops | Real-time, free/low-cost | No output quality signal |
| **Deterministic Correctness** | Labels, JSON, regex, math, SQL/code | 100% precise binary pass/fail, fast | Fails on open-ended generation |
| **Similarity** | Translation, regression sanity baselines | Fast, repeatable, no runtime LLM | Penalizes paraphrasing; ground-truth trap |
