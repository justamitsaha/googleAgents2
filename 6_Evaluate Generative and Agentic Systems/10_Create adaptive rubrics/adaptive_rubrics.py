"""Offline models of Adaptive Rubrics, Fixed Meta-Rubric validation, and Stratified Aggregation."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


def recommend_rubric_type(
    *,
    open_ended_variety: bool,
    strict_longitudinal_tracking: bool,
    internal_tool_triage: bool = False,
) -> str:
    """Select Fixed vs Adaptive+Meta-Rubric evaluation strategy."""
    if internal_tool_triage or (open_ended_variety and not strict_longitudinal_tracking):
        return "adaptive_with_meta_rubric"
    return "fixed"


@dataclass(frozen=True)
class AdaptiveCriterion:
    name: str
    operational_rule: str
    weight: float = 1.0


@dataclass(frozen=True)
class GeneratedRubric:
    task_id: str
    domain: str
    prompt: str
    criteria: tuple[AdaptiveCriterion, ...]
    scale_min: int = 1
    scale_max: int = 5


class FixedMetaRubric:
    """Unchanging meta-rubric grading generated adaptive rubrics before grading outputs."""

    _NONSENSE_OR_BROAD_PHRASES = (
        "be awesome",
        "good vibes",
        "high-quality output",
        "follows directions",
        "vibes match",
        "universe",
        "anything good",
    )

    def audit(self, rubric: GeneratedRubric) -> dict[str, Any]:
        """Verify specificity, valid scale bounds, prompt relevance, and zero nonsense criteria."""
        failures: list[str] = []

        if rubric.scale_min != 1 or rubric.scale_max != 5:
            failures.append("non_standard_scale")
        if len(rubric.criteria) < 2:
            failures.append("too_narrow_criteria_count")
        elif len(rubric.criteria) > 6:
            failures.append("too_broad_criteria_count")

        prompt_lower = rubric.prompt.lower()
        combined_rules = " ".join(
            f"{c.name} {c.operational_rule}".lower() for c in rubric.criteria
        )
        for bad in self._NONSENSE_OR_BROAD_PHRASES:
            if bad in combined_rules:
                failures.append(f"vague_or_nonsensical_criterion:{bad}")

        # Verify at least one non-trivial prompt keyword/domain cue appears in generated rules
        domain_cues: dict[str, tuple[str, ...]] = {
            "poetry": ("syllable", "haiku", "stanza", "imagery", "verse"),
            "code_debug": ("deadlock", "root", "bug", "fix", "async", "code"),
            "legal_brief": ("citation", "clause", "statute", "precedent", "legal"),
            "tool_call": ("parameter", "argument", "schema", "tool", "output"),
        }
        cues = domain_cues.get(rubric.domain, ())
        rule_words = set(re.findall(r"[a-z0-9_]+", combined_rules))
        prompt_words = set(re.findall(r"[a-z0-9_]+", prompt_lower))
        if cues and not (set(cues) & (rule_words | prompt_words)):
            failures.append("missing_domain_alignment")
        if cues and not (set(cues) & rule_words):
            failures.append("rubric_ignores_prompt_intent")

        return {
            "passed": not failures,
            "failures": failures,
        }


class AdaptiveRubricGenerator:
    """Dynamically builds input- and tool-context-specific rubrics."""

    def generate_for_query(self, *, task_id: str, prompt: str, domain: str) -> GeneratedRubric:
        """Synthesize domain-matched adaptive criteria directly from query intent."""
        if domain == "poetry":
            criteria = (
                AdaptiveCriterion("Syllable & Form Adherence", "Follow exact requested poetic structure (e.g. 5-7-5 haiku syllables)."),
                AdaptiveCriterion("Seasonal Imagery", "Evoke vivid imagery matching the prompt topic without prose filler."),
            )
        elif domain == "code_debug":
            criteria = (
                AdaptiveCriterion("Root-Cause Diagnosis", "Pinpoint exact deadlock or async race mechanism in code."),
                AdaptiveCriterion("Verified Working Fix", "Provide lock-safe async fix preserving function signature."),
            )
        elif domain == "legal_brief":
            criteria = (
                AdaptiveCriterion("Controlling Precedent", "Cite exact statute or case precedent without fabricated citations."),
                AdaptiveCriterion("Neutral Legal Precision", "Address jurisdictional scope and clause implications unambiguously."),
            )
        else:
            criteria = (
                AdaptiveCriterion("Constraint Satisfaction", "Satisfy every explicit input constraint clearly."),
                AdaptiveCriterion("Factual Soundness", "Include zero unsupported claims against context."),
            )
        return GeneratedRubric(task_id=task_id, domain=domain, prompt=prompt, criteria=criteria)

    def generate_for_tool_call(
        self,
        *,
        task_id: str,
        tool_name: str,
        user_goal: str,
    ) -> GeneratedRubric:
        """Generate context-adapted rubrics for inspecting internal agent tool performance."""
        criteria = (
            AdaptiveCriterion(
                "Tool Selection & Parameter Accuracy",
                f"Call tool '{tool_name}' with valid typed parameters matching '{user_goal}'.",
            ),
            AdaptiveCriterion(
                "Downstream Output Handling",
                f"Interpret '{tool_name}' output accurately without dropping errors or miscomputing.",
            ),
        )
        return GeneratedRubric(
            task_id=task_id,
            domain="tool_call",
            prompt=f"Evaluate tool {tool_name} for: {user_goal}",
            criteria=criteria,
        )


@dataclass(frozen=True)
class ScoredAdaptiveEval:
    task_id: str
    domain: str
    score: float  # normalized onto rubric scale [1..5]
    component_name: str | None = None


class AdaptiveEvaluationPipeline:
    """Couples AdaptiveRubricGenerator, FixedMetaRubric auditing, and domain-stratified aggregation."""

    def __init__(self, meta_rubric: FixedMetaRubric | None = None) -> None:
        self.meta_rubric = meta_rubric or FixedMetaRubric()
        self.evaluated: list[ScoredAdaptiveEval] = []

    def evaluate_with_rubric(
        self,
        *,
        rubric: GeneratedRubric,
        score: float,
        component_name: str | None = None,
    ) -> ScoredAdaptiveEval:
        """Gate every adaptive rubric against FixedMetaRubric before accepting any score."""
        audit = self.meta_rubric.audit(rubric)
        if not audit["passed"]:
            raise ValueError(f"Adaptive rubric failed Meta-Rubric audit: {audit['failures']}")
        if not (rubric.scale_min <= score <= rubric.scale_max):
            raise ValueError(f"Score {score} outside [{rubric.scale_min}, {rubric.scale_max}]")
        entry = ScoredAdaptiveEval(
            task_id=rubric.task_id,
            domain=rubric.domain,
            score=score,
            component_name=component_name,
        )
        self.evaluated.append(entry)
        return entry

    def aggregate_scores(self, *, stratify_by_domain: bool = True) -> dict[str, Any]:
        """Compute domain-stratified metrics, warning when mixing incompatible task domains."""
        if not self.evaluated:
            return {"by_domain": {}, "weakest_tools": [], "warnings": []}

        by_domain: dict[str, list[float]] = defaultdict(list)
        by_tool: dict[str, list[float]] = defaultdict(list)
        for item in self.evaluated:
            by_domain[item.domain].append(item.score)
            if item.component_name:
                by_tool[item.component_name].append(item.score)

        domain_means = {
            dom: round(sum(vals) / len(vals), 3) for dom, vals in by_domain.items()
        }
        tool_means = sorted(
            ((tool, round(sum(vals) / len(vals), 3)) for tool, vals in by_tool.items()),
            key=lambda pair: pair[1],
        )

        if stratify_by_domain:
            return {
                "mode": "stratified_by_domain",
                "by_domain": domain_means,
                "weakest_tools": tool_means,
                "warnings": [],
            }

        naive_global = round(sum(i.score for i in self.evaluated) / len(self.evaluated), 3)
        warnings: list[str] = []
        if len(by_domain) > 1:
            warnings.append(
                f"misleading_aggregation: naive mean ({naive_global}) blends incompatible rubrics across {sorted(by_domain.keys())}"
            )
        return {
            "mode": "naive_unstratified_global",
            "naive_global_mean": naive_global,
            "by_domain": domain_means,
            "weakest_tools": tool_means,
            "warnings": warnings,
        }
