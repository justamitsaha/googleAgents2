"""Offline demo showing Adaptive Rubrics, Meta-Rubric gating, tool malfunction triage, and aggregation."""

from __future__ import annotations

import json

from adaptive_rubrics import (
    AdaptiveCriterion,
    AdaptiveEvaluationPipeline,
    AdaptiveRubricGenerator,
    FixedMetaRubric,
    GeneratedRubric,
    recommend_rubric_type,
)


def run_demo() -> dict[str, object]:
    """Run dynamic rubric generation, meta-rubric rejection, tool triage, and stratified aggregation."""
    gen = AdaptiveRubricGenerator()
    pipeline = AdaptiveEvaluationPipeline(FixedMetaRubric())

    # 1. Method recommendation
    fixed_rec = recommend_rubric_type(open_ended_variety=False, strict_longitudinal_tracking=True)
    adaptive_rec = recommend_rubric_type(open_ended_variety=True, strict_longitudinal_tracking=False)

    # 2. Bad ephemeral adaptive rubric rejected by FixedMetaRubric
    bad_generated = GeneratedRubric(
        task_id="bad-1",
        domain="poetry",
        prompt="Write a haiku about autumn",
        criteria=(AdaptiveCriterion("Vibe", "Must have good vibes and high-quality output"),),
    )
    bad_audit = pipeline.meta_rubric.audit(bad_generated)

    # 3. Valid adaptive rubrics across incompatible domains: poetry vs legal_brief
    poetry_rubric = gen.generate_for_query(task_id="t-poem", prompt="Write a haiku about autumn rain", domain="poetry")
    code_rubric = gen.generate_for_query(task_id="t-code", prompt="Debug this async deadlock", domain="code_debug")
    legal_rubric = gen.generate_for_query(task_id="t-legal", prompt="Draft NDA clause summary", domain="legal_brief")

    pipeline.evaluate_with_rubric(rubric=poetry_rubric, score=4.9)
    pipeline.evaluate_with_rubric(rubric=code_rubric, score=4.5)
    pipeline.evaluate_with_rubric(rubric=legal_rubric, score=2.2)

    # 4. Internal tool failure triage during hill climbing
    tool_ok = gen.generate_for_tool_call(task_id="tool-1", tool_name="order_lookup", user_goal="Fetch invoice #99")
    tool_weak = gen.generate_for_tool_call(task_id="tool-2", tool_name="tax_calculator", user_goal="Compute EU VAT")
    pipeline.evaluate_with_rubric(rubric=tool_ok, score=4.8, component_name="order_lookup")
    pipeline.evaluate_with_rubric(rubric=tool_weak, score=1.9, component_name="tax_calculator")

    stratified = pipeline.aggregate_scores(stratify_by_domain=True)
    naive_blended = pipeline.aggregate_scores(stratify_by_domain=False)

    return {
        "fixed_rec": fixed_rec,
        "adaptive_rec": adaptive_rec,
        "poetry_criteria_names": [c.name for c in poetry_rubric.criteria],
        "code_criteria_names": [c.name for c in code_rubric.criteria],
        "bad_rubric_rejected_by_meta": not bad_audit["passed"],
        "bad_rubric_failures": bad_audit["failures"],
        "stratified_domain_scores": stratified["by_domain"],
        "weakest_tool_identified": stratified["weakest_tools"][0],
        "naive_blend_mean": naive_blended["naive_global_mean"],
        "naive_blend_warnings": naive_blended["warnings"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
