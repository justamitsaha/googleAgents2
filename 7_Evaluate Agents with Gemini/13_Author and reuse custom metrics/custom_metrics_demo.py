"""Offline demo of Custom LLM vs. Custom Code authoring, mixing, reuse, and duplication."""

from __future__ import annotations

import json

from custom_metrics_authoring import (
    CustomCodeMetric,
    CustomLLMMetric,
    ReusableMetricRegistry,
    TraceSample,
    recommend_custom_metric_kind,
)


def run_demo() -> dict[str, object]:
    """Author tone & schema metrics, mix across offline + online targets, and duplicate safely."""
    tone_kind = recommend_custom_metric_kind(verifiable_in_code=False)
    schema_kind = recommend_custom_metric_kind(verifiable_in_code=True)

    # 1. Author Custom LLM metric from Sample template and edit for calm tone
    tone_metric = CustomLLMMetric.from_sample_template(
        name="support_tone",
        criterion="Calm Professionalism Under Pressure",
        instruction="Score whether the support reply remains calm and constructive during P1 outages.",
    )

    # 2. Author deterministic Custom code metric verifying required structured payload
    payload_metric = CustomCodeMetric(
        name="structured_tool_result",
        description="Confirm lookup tool returned dict containing ticket_id and status.",
        check_fn=lambda s: {"ticket_id", "status"}.issubset(s.tool_output.keys()),
    )

    registry = ReusableMetricRegistry()
    registry.register(tone_metric)
    registry.register(payload_metric)

    sample = TraceSample(
        sample_id="triage_turn_1",
        user_prompt="Everything is down and your service failed us!",
        agent_reply="I understand the urgency. Stay calm—I have escalated ticket #42 right away.",
        tool_output={"ticket_id": "TCK-42", "status": "escalated"},
    )

    # 3. Mix both metrics in offline evaluation AND reuse identically in online monitor
    offline_eval = registry.evaluate(
        "offline_exp_1", ["support_tone", "structured_tool_result"], sample
    )
    online_monitor = registry.evaluate(
        "online_mon_prod", ["support_tone", "structured_tool_result"], sample
    )

    # 4. Modifying in place fails because existing runs depend on support_tone; duplicate instead
    in_place_blocked = False
    try:
        registry.update_in_place("support_tone", criteria=("Clarity",))
    except RuntimeError:
        in_place_blocked = True

    variant = registry.duplicate_metric(
        "support_tone",
        "support_tone_v2",
        criteria=("Calm Professionalism Under Pressure", "Clarity"),
    )

    return {
        "recommended_kinds": {"tone": tone_kind, "tool_schema": schema_kind},
        "offline_eval": offline_eval,
        "online_monitor_parity": offline_eval["scores"] == online_monitor["scores"],
        "in_place_mutation_blocked": in_place_blocked,
        "duplicated_variant_criteria": list(variant.criteria),  # type: ignore[union-attr]
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
