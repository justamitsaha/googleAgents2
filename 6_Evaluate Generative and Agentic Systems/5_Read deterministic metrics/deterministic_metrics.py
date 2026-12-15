"""Offline deterministic evaluation: Operational Telemetry, Rule Checks, and Similarity Trap."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


_WORD_RE = re.compile(r"[a-z0-9']+")


def _tokenize_words(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


@dataclass(frozen=True)
class ToolInvocationTrace:
    tool_name: str
    latency_ms: float
    cost_usd: float
    success: bool
    contributed_to_success: bool = True


@dataclass(frozen=True)
class TurnTelemetry:
    """GenAI + interaction + downstream telemetry captured for one agent turn."""

    turn_id: str
    ttft_ms: float
    ttlt_ms: float
    prompt_tokens: int
    completion_tokens: int
    modality: str  # text | image | audio | video
    llm_cost_usd: float
    inter_turn_delay_s: float = 0.0
    host_cpu_pct: float = 0.0
    tool_calls: tuple[ToolInvocationTrace, ...] = ()


class TelemetryAnalyzer:
    """Aggregates operational latency, multi-modal + tool costs, loops, and p90 pruning insights."""

    def aggregate(
        self,
        turns: list[TurnTelemetry],
        *,
        tool_loop_threshold: int = 5,
    ) -> dict[str, Any]:
        if not turns:
            return {"turn_count": 0, "prunable_tools": []}

        ttfts = [t.ttft_ms for t in turns]
        ttlts = sorted(t.ttlt_ms for t in turns)
        p90_idx = min(len(ttlts) - 1, max(0, math.ceil(0.9 * len(ttlts)) - 1))
        p90_ttlt = ttlts[p90_idx]

        cost_by_modality: dict[str, float] = {}
        external_tool_cost = 0.0
        tool_total = 0
        tool_success = 0
        loop_turns: list[str] = []

        # Track slow p90 tool presence vs actual task contribution
        tool_in_p90: Counter[str] = Counter()
        tool_contributed: Counter[str] = Counter()
        slow_turns_count = 0

        for turn in turns:
            cost_by_modality[turn.modality] = round(
                cost_by_modality.get(turn.modality, 0.0) + turn.llm_cost_usd, 6
            )
            if len(turn.tool_calls) >= tool_loop_threshold:
                loop_turns.append(turn.turn_id)

            is_slow = turn.ttlt_ms >= p90_ttlt
            if is_slow:
                slow_turns_count += 1

            seen_in_turn: set[str] = set()
            for tc in turn.tool_calls:
                external_tool_cost += tc.cost_usd
                tool_total += 1
                if tc.success:
                    tool_success += 1
                if tc.contributed_to_success:
                    tool_contributed[tc.tool_name] += 1
                if is_slow and tc.tool_name not in seen_in_turn:
                    tool_in_p90[tc.tool_name] += 1
                    seen_in_turn.add(tc.tool_name)

        prunable_tools: list[str] = []
        for tool_name, slow_hits in tool_in_p90.items():
            slow_share = slow_hits / max(1, slow_turns_count)
            useful_share = tool_contributed[tool_name] / max(1, len(turns))
            if slow_share >= 0.80 and useful_share <= 0.15:
                prunable_tools.append(tool_name)

        total_tokens = sum(t.prompt_tokens + t.completion_tokens for t in turns)
        total_cost = round(sum(cost_by_modality.values()) + external_tool_cost, 6)

        return {
            "turn_count": len(turns),
            "avg_ttft_ms": round(sum(ttfts) / len(ttfts), 2),
            "p90_ttlt_ms": p90_ttlt,
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost,
            "cost_by_modality_usd": cost_by_modality,
            "external_tool_cost_usd": round(external_tool_cost, 6),
            "tool_success_rate": round(tool_success / tool_total, 4) if tool_total else 1.0,
            "loop_detected_turns": loop_turns,
            "prunable_tools": sorted(prunable_tools),
        }


# --- 6 Deterministic Correctness Checks ---


def exact_match(prediction: str, reference: str, *, normalize: bool = True) -> int:
    """Return 1 for exact character match (optionally normalized), else 0."""
    if normalize:
        pred = " ".join(prediction.strip().lower().split())
        ref = " ".join(reference.strip().lower().split())
        return int(pred == ref)
    return int(prediction == reference)


def absolute_error(prediction: float, target: float, *, max_error: float | None = None) -> dict[str, Any]:
    """Compute |prediction - target| and relative percentage error against optional tolerance."""
    abs_err = round(abs(prediction - target), 4)
    pct_err = round((abs_err / abs(target)) * 100.0, 2) if target != 0 else 0.0
    within_tol = True if max_error is None else (abs_err <= max_error)
    return {"abs_error": abs_err, "pct_error": pct_err, "within_tolerance": within_tol}


def validate_json_schema(payload: dict[str, Any], schema: dict[str, type]) -> dict[str, Any]:
    """Verify exact keys and strict value types (distinguishing bool from int/float)."""
    errors: list[str] = []
    for key, expected_type in schema.items():
        if key not in payload:
            errors.append(f"Missing required key: {key}")
            continue
        val = payload[key]
        if expected_type is bool:
            if not isinstance(val, bool):
                errors.append(f"Key '{key}' expected bool, got {type(val).__name__}")
        elif expected_type in (float, int):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                errors.append(f"Key '{key}' expected {expected_type.__name__}, got {type(val).__name__}")
        elif not isinstance(val, expected_type):
            errors.append(f"Key '{key}' expected {expected_type.__name__}, got {type(val).__name__}")
    return {"valid": not errors, "errors": errors}


def regex_check(
    text: str,
    *,
    must_match: str | None = None,
    must_not_match: str | None = None,
) -> dict[str, Any]:
    """Enforce format patterns (e.g. email) and block sensitive patterns (e.g. cards)."""
    matched_required = True if must_match is None else bool(re.search(must_match, text))
    forbidden_hits = re.findall(must_not_match, text) if must_not_match else []
    passed = matched_required and not forbidden_hits
    return {"passed": passed, "matched_required": matched_required, "forbidden_hits": forbidden_hits}


_LANG_STOPWORDS: dict[str, frozenset[str]] = {
    "es": frozenset({"el", "la", "los", "las", "de", "y", "en", "que", "su", "reembolso", "hola"}),
    "en": frozenset({"the", "is", "are", "and", "your", "of", "for", "with", "refund", "hello"}),
}


def heuristic_language(text: str) -> str:
    """Detect Spanish ('es') vs English ('en') heuristically from function words."""
    tokens = set(_tokenize_words(text))
    es_hits = len(tokens & _LANG_STOPWORDS["es"])
    en_hits = len(tokens & _LANG_STOPWORDS["en"])
    if es_hits > en_hits:
        return "es"
    if en_hits > es_hits:
        return "en"
    return "unknown"


def execute_python_function_check(
    code: str,
    *,
    fn_name: str,
    test_cases: list[tuple[tuple[Any, ...], Any]],
) -> dict[str, Any]:
    """Compile and run generated Python function against unit cases cleanly offline."""
    safe_globals: dict[str, Any] = {
        "__builtins__": {
            "abs": abs,
            "len": len,
            "max": max,
            "min": min,
            "range": range,
            "round": round,
            "sum": sum,
        }
    }
    local_ns: dict[str, Any] = {}
    try:
        exec(compile(code, "<candidate>", "exec"), safe_globals, local_ns)
        fn = local_ns.get(fn_name)
        if not callable(fn):
            return {"passed": False, "passed_cases": 0, "total_cases": len(test_cases), "error": f"Missing {fn_name}"}
        passed = 0
        for args, expected in test_cases:
            if fn(*args) == expected:
                passed += 1
        return {
            "passed": passed == len(test_cases),
            "passed_cases": passed,
            "total_cases": len(test_cases),
            "error": None,
        }
    except Exception as exc:
        return {"passed": False, "passed_cases": 0, "total_cases": len(test_cases), "error": str(exc)}


# --- Similarity Metrics (BLEU-1 Precision & ROUGE-1 Recall) ---


def bleu1_precision(candidate: str, reference: str) -> float:
    """Clipped unigram precision (BLEU-1 precision)."""
    cand_counts = Counter(_tokenize_words(candidate))
    ref_counts = Counter(_tokenize_words(reference))
    if not cand_counts:
        return 0.0
    clipped = sum(min(cnt, ref_counts[w]) for w, cnt in cand_counts.items())
    return round(clipped / sum(cand_counts.values()), 4)


def rouge1_recall(candidate: str, reference: str) -> float:
    """Clipped unigram recall (ROUGE-1 recall)."""
    cand_counts = Counter(_tokenize_words(candidate))
    ref_counts = Counter(_tokenize_words(reference))
    if not ref_counts:
        return 0.0
    overlap = sum(min(cand_counts[w], cnt) for w, cnt in ref_counts.items())
    return round(overlap / sum(ref_counts.values()), 4)


def rouge1_f1(candidate: str, reference: str) -> float:
    """Harmonic mean of BLEU-1 unigram precision and ROUGE-1 recall."""
    p = bleu1_precision(candidate, reference)
    r = rouge1_recall(candidate, reference)
    return round((2.0 * p * r) / (p + r), 4) if (p + r) > 0 else 0.0
