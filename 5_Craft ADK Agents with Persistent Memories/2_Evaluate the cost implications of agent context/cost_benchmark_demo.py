"""Benchmark demo comparing Naive O(N^2) full-log context vs Optimized 3-strategy pipeline."""

from __future__ import annotations

import json

from context_cost_optimizer import WorkflowStep, simulate_naive_vs_optimized


def run_benchmark_demo() -> dict[str, object]:
    steps = [
        WorkflowStep("step1_verify", "Step 1: Verify customer identity and order_id before disclosing refund rules. " * 4),
        WorkflowStep("step2_refund", "Step 2: Apply regional refund tiers, customs rules, and issue credit memo. " * 4),
    ]
    kb = {
        f"topic_{i}": f"Reference policy article #{i} with detailed compliance rules and exceptions. " * 5
        for i in range(1, 10)
    }
    kb["customs_duty_fees"] = "Customs duty fees on cross-border returns are refunded only for defective items."

    queries = [
        f"Turn {i}: Check customs duty fees and order status for my verbose support ticket " + ("details " * 12)
        for i in range(1, 13)
    ]

    return simulate_naive_vs_optimized(
        user_queries=queries,
        assistant_reply_tokens=40,
        max_context_window=900,
        steps=steps,
        knowledge_base=kb,
        pinned_facts=["order_id=ORD-900"],
        history_cap_tokens=110,
    )


if __name__ == "__main__":
    print(json.dumps(run_benchmark_demo(), indent=2))
