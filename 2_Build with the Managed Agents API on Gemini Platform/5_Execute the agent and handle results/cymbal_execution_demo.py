"""Cymbal Retail execution demo showing streaming + usage capture and drop-fallback polling."""

from __future__ import annotations

import json
from dataclasses import asdict

from execution_runtime import (
    DeclineReport,
    ExecutionDataPlane,
    RunStep,
    StepContentPart,
    UsageMetrics,
    consume_stream_with_poll_fallback,
)


def cymbal_step_producer(
    _agent: str,
    _task: str,
    response_format: type[DeclineReport] | None,
) -> tuple[list[RunStep], UsageMetrics]:
    """Simulate a 3-iteration reason-act loop ending with a trailing empty model_output step."""
    report_payload = {
        "region": "Northeast",
        "quarter": "Q3",
        "classification": "STOCK_PROBLEM",
        "worst_five": [
            {"sku": "UMB-101", "change_pct": -40.0, "on_hand": 0},
            {"sku": "UMB-102", "change_pct": -35.0, "on_hand": 12},
            {"sku": "UMB-103", "change_pct": -30.0, "on_hand": 8},
            {"sku": "UMB-104", "change_pct": -24.0, "on_hand": 5},
            {"sku": "UMB-105", "change_pct": -20.0, "on_hand": 0},
        ],
    }
    final_text = (
        json.dumps(report_payload)
        if response_format is DeclineReport
        else "Northeast umbrella sales dropped 18% due to stockouts on top 5 SKUs."
    )

    steps = [
        RunStep(type="model_output", content=(StepContentPart("Plan: read Q3 sales file first."),)),
        RunStep(type="function_call", tool_name="filesystem_read", arguments={"path": "/.agent/data/q3_sales.json"}),
        RunStep(type="function_result", tool_name="filesystem_read", result="7 SKUs loaded"),
        RunStep(type="model_output", content=(StepContentPart("Rank declines and check live inventory."),)),
        RunStep(type="function_call", tool_name="inventory_mcp", arguments={"skus": ["UMB-101", "UMB-102"]}),
        RunStep(type="function_result", tool_name="inventory_mcp", result="OUT_OF_STOCK / CRITICAL_LOW"),
        RunStep(type="model_output", content=(StepContentPart(final_text),)),
        # Simulates the trailing empty step Lesson 5 warns about!
        RunStep(type="model_output", content=()),
    ]
    usage = UsageMetrics(input_tokens=1420, output_tokens=310, thought_tokens=890)
    return steps, usage


if __name__ == "__main__":
    plane = ExecutionDataPlane(step_producer=cymbal_step_producer)

    streamed = consume_stream_with_poll_fallback(
        plane,
        agent="cymbal-merch-analyst",
        task="Analyze Q3 Northeast umbrella decline.",
        response_format=DeclineReport,
    )
    dropped = consume_stream_with_poll_fallback(
        plane,
        agent="cymbal-merch-analyst",
        task="Analyze Q3 Northeast umbrella decline.",
        response_format=DeclineReport,
        drop_after_events=4,
    )

    print("Streamed run:", json.dumps({
        "fell_back_to_poll": streamed["fell_back_to_poll"],
        "thought_tokens": streamed["usage_from_stream"].thought_tokens,
        "classification": streamed["output"].classification,
        "worst_five_count": len(streamed["output"].worst_five),
    }, indent=2))
    print("Dropped stream fallback:", json.dumps({
        "fell_back_to_poll": dropped["fell_back_to_poll"],
        "usage_on_polled_run": dropped["usage_on_polled_run"],
        "worst_first_sku": asdict(dropped["output"].worst_five[0]),
    }, indent=2))
