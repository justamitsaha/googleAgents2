"""Offline demo running Operational Telemetry, 6 Deterministic Checks, and the Similarity Trap."""

from __future__ import annotations

import json

from deterministic_metrics import (
    TelemetryAnalyzer,
    ToolInvocationTrace,
    TurnTelemetry,
    absolute_error,
    bleu1_precision,
    exact_match,
    execute_python_function_check,
    heuristic_language,
    regex_check,
    rouge1_f1,
    rouge1_recall,
    validate_json_schema,
)


def run_demo() -> dict[str, object]:
    """Demonstrate telemetry analysis, all 6 deterministic rules, and Output A vs Output B trap."""
    # 1. Operational Telemetry + p90 heavy low-value tool + loop spike
    heavy = ToolInvocationTrace("legacy_crm_enricher", latency_ms=1400.0, cost_usd=0.04, success=True, contributed_to_success=False)
    fast = ToolInvocationTrace("order_lookup", latency_ms=45.0, cost_usd=0.002, success=True, contributed_to_success=True)
    traces = [
        TurnTelemetry(f"t-{i}", ttft_ms=110.0, ttlt_ms=320.0, prompt_tokens=150, completion_tokens=40, modality="text", llm_cost_usd=0.001, tool_calls=(fast,))
        for i in range(1, 9)
    ] + [
        TurnTelemetry("t-9", ttft_ms=150.0, ttlt_ms=1900.0, prompt_tokens=300, completion_tokens=60, modality="image", llm_cost_usd=0.015, tool_calls=(heavy,)),
        TurnTelemetry("t-10", ttft_ms=140.0, ttlt_ms=2100.0, prompt_tokens=320, completion_tokens=50, modality="text", llm_cost_usd=0.002, tool_calls=(heavy, fast, fast, fast, fast)),
    ]
    telemetry = TelemetryAnalyzer().aggregate(traces, tool_loop_threshold=5)

    # 2. All 6 deterministic checks
    em = exact_match("  Refund_Approved \n", "refund_approved")
    err = absolute_error(14.00, 14.50, max_error=0.50)
    schema = validate_json_schema({"refund_amount": 14.00, "eligible": True}, {"refund_amount": float, "eligible": bool})
    rx = regex_check("Notify user@example.com for order.", must_match=r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", must_not_match=r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
    lang = heuristic_language("Hola, su reembolso ha sido aprobado.")
    code_exec = execute_python_function_check(
        "def calc_refund(price, fee_pct):\n    return round(price * (1 - fee_pct), 2)\n",
        fn_name="calc_refund",
        test_cases=[((100.0, 0.15), 85.0), ((20.0, 0.10), 18.0)],
    )

    # 3. Single ground truth trap (exact lesson example)
    reference = "Customer requested a refund for a damaged shirt. Refund approved."
    output_a_paraphrase = "A shirt was damaged, so the user asked for a refund, which we granted."
    output_b_stuffing = "Refund approved shirt damaged customer shirt refund shirt."

    sim_a = {
        "bleu1": bleu1_precision(output_a_paraphrase, reference),
        "rouge1_recall": rouge1_recall(output_a_paraphrase, reference),
        "rouge1_f1": rouge1_f1(output_a_paraphrase, reference),
    }
    sim_b = {
        "bleu1": bleu1_precision(output_b_stuffing, reference),
        "rouge1_recall": rouge1_recall(output_b_stuffing, reference),
        "rouge1_f1": rouge1_f1(output_b_stuffing, reference),
    }

    return {
        "telemetry_avg_ttft_ms": telemetry["avg_ttft_ms"],
        "telemetry_p90_ttlt_ms": telemetry["p90_ttlt_ms"],
        "telemetry_total_cost_usd": telemetry["total_cost_usd"],
        "loop_turns": telemetry["loop_detected_turns"],
        "prunable_slow_tools": telemetry["prunable_tools"],
        "deterministic": {
            "exact_match": em,
            "refund_abs_error": err["abs_error"],
            "schema_valid": schema["valid"],
            "regex_passed": rx["passed"],
            "detected_lang": lang,
            "code_exec_passed": code_exec["passed"],
        },
        "single_ground_truth_trap": {
            "accurate_paraphrase_scores": sim_a,
            "gibberish_stuffing_scores": sim_b,
            "gibberish_beat_paraphrase_bleu1": sim_b["bleu1"] > sim_a["bleu1"],
            "gibberish_beat_paraphrase_f1": sim_b["rouge1_f1"] > sim_a["rouge1_f1"],
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
