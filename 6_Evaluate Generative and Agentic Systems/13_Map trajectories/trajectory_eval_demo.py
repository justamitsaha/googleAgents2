"""Offline demo running the 7-step sales query golden trajectory vs fragile recovery & failures."""

from __future__ import annotations

import json

from trajectory_evaluator import (
    AgentTrajectory,
    GoldenTrajectory,
    ReActStep,
    evaluate_trajectory,
    prioritize_hill_climb_fixes,
)


def build_sales_golden() -> GoldenTrajectory:
    return GoldenTrajectory(
        expected_actions=(
            ("calculate_date_offset", {"days": 1}),
            ("historical_sales", {"item_id": "A17", "date": "2026-01-26"}),
        ),
        expected_answer_substring="4882",
    )


def run_demo() -> dict[str, object]:
    """Compare clean 7-step sales trajectory, fragile recovery, extra-step path, and loops."""
    golden = build_sales_golden()

    # 1. Clean 7-step trajectory matching lesson walkthrough
    clean_sales = AgentTrajectory(
        trace_id="sales-clean-7step",
        query="What were yesterday's sales of item A17?",
        steps=(
            ReActStep(1, "thought", "Determine yesterday's date and query historical sales."),
            ReActStep(2, "action", "calculate_date_offset(days=1)", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ReActStep(3, "observation", "Result: 2026-01-26"),
            ReActStep(4, "thought", "Now query historical_sales for A17 on 2026-01-26."),
            ReActStep(5, "action", "historical_sales", tool_name="historical_sales", tool_args={"item_id": "A17", "date": "2026-01-26"}),
            ReActStep(6, "observation", "Result: 4882"),
            ReActStep(7, "final_answer", "Yesterday, January 26, 2026, sales of item A17 were 4882 units."),
        ),
        final_answer="Yesterday, January 26, 2026, sales of item A17 were 4882 units.",
    )

    # 2. Fragile recovery: wrong tool parameter + error + retry loop before succeeding final answer!
    fragile_sales = AgentTrajectory(
        trace_id="sales-fragile-recovery",
        query="What were yesterday's sales of item A17?",
        steps=(
            ReActStep(1, "thought", "Guess offset -1"),
            ReActStep(2, "action", "calculate_date_offset(days=-1)", tool_name="calculate_date_offset", tool_args={"days": -1}),
            ReActStep(3, "observation", "Error: negative days unsupported", had_error=True),
            ReActStep(4, "action", "calculate_date_offset(days=1)", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ReActStep(5, "observation", "Result: 2026-01-26"),
            ReActStep(6, "action", "historical_sales", tool_name="historical_sales", tool_args={"item_id": "A17", "date": "2026-01-26"}),
            ReActStep(7, "observation", "Result: 4882"),
            ReActStep(8, "final_answer", "Sales of item A17 were 4882 units."),
        ),
        final_answer="Sales of item A17 were 4882 units.",
    )

    # 3. Stagnant loop failure
    loop_sales = AgentTrajectory(
        trace_id="sales-loop-stagnation",
        query="What were yesterday's sales of item A17?",
        steps=(
            ReActStep(1, "action", "date 1", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ReActStep(2, "action", "date 2", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ReActStep(3, "action", "date 3", tool_name="calculate_date_offset", tool_args={"days": 1}),
            ReActStep(4, "final_answer", "Unable to retrieve sales figures."),
        ),
        final_answer="Unable to retrieve sales figures.",
    )

    clean_eval = evaluate_trajectory(clean_sales, golden)
    fragile_eval = evaluate_trajectory(fragile_sales, golden)
    loop_eval = evaluate_trajectory(loop_sales, golden)
    priorities = prioritize_hill_climb_fixes([clean_sales, fragile_sales, loop_sales], golden)

    return {
        "clean_exact_match": clean_eval["exact_action_match"],
        "clean_fragile_recovery": clean_eval["fragile_recovery"],
        "fragile_final_answer_ok": fragile_eval["final_answer_correct"],
        "fragile_internal_error_rate": fragile_eval["internal_error_rate"],
        "fragile_recovery_flagged": fragile_eval["fragile_recovery"],
        "loop_stagnation_flagged": loop_eval["loop_stagnation_detected"],
        "hill_climb_priorities": priorities,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
