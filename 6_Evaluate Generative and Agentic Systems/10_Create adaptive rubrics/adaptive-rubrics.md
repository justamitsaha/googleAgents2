# Adaptive Rubrics, Fixed Meta-Rubric Guardrails, and Stratified Evaluation

## Purpose of This Document

Traditional **fixed rubrics** apply the exact same static checklist to every test case. That rigidity makes them reliable for narrow compliance workflows, yet turns them into a bottleneck whenever an agent must handle wildly different open-ended tasks or when you need to diagnose *which* internal tool call failed inside a multi-step trace.

This guide explains **why** adaptive rubrics complement fixed rubrics, **what risks** arise when evaluation criteria are generated dynamically, and **how** to keep adaptive evaluation trustworthy by pairing it with two deterministic guardrails: an unchanging **fixed meta-rubric** gate and **domain-stratified aggregation**.

---

## What This Document Covers

- **Why adaptive rubrics exist** and when to choose them over fixed rubrics (`recommend_rubric_type`).
- **Internal agent diagnostics while hill climbing**, using context-adapted per-tool rubrics to isolate failing components.
- **The three core risks** of adaptive rubrics: lack of auditability, generator inconsistency/nonsense, and misleading cross-domain averages.
- **The Fixed Meta-Rubric guardrail** (`FixedMetaRubric`) that validates scale bounds, criteria count, specificity, and prompt-intent alignment before any score is recorded.
- **Domain-stratified and per-tool reporting** (`AdaptiveEvaluationPipeline.aggregate_scores`) to prevent silent metric distortion.
- **End-to-end walkthrough** linking [the SDD specification](specs/adaptive-rubrics.md), [the implementation](adaptive_rubrics.py), [the runnable demo](adaptive_rubrics_demo.py), and [the offline unit tests](tests/test_adaptive_rubrics.py).
- **Applying these principles from scratch** in any new agent project.

---

## 1. Why Adaptive Rubrics Complement Fixed Rubrics

### The Limit of Static Checklists on Heterogeneous Inputs

Imagine evaluating a general-purpose assistant across two back-to-back user turns:

1. *"Write a haiku about autumn."*
2. *"Debug this Python async deadlock."*

A fixed rubric cannot evaluate both requests with precision. If you write a single static checklist specific enough for haiku syllable counts, it makes no sense for `asyncio` lock debugging. If you broaden the checklist so it applies to both (for example, *"Follows directions"* or *"Produces high-quality output"*), the rubric becomes too vague to catch real domain failures such as an extra syllable or a subtle lock-ordering bug.

An **adaptive rubric** solves this by having a generator inspect each input prompt and its context, then synthesize a tailored rubric specifically for that request—enforcing poetic form and seasonal imagery on turn 1, and root-cause diagnosis plus a lock-safe fix on turn 2.

### Accelerating Malfunction Analysis While Hill Climbing

Adaptive rubrics are equally valuable *inside* an agent workflow during iterative improvement (**hill climbing**):

- End-to-end task success scores tell you *that* a multi-step agent failed, not *where* it failed.
- By generating context-adapted rubrics for individual internal tool calls (for example, `order_lookup` vs. `tax_calculator`), you can grade tool selection, typed argument accuracy, and downstream output handling per component.
- Sorting components by mean score immediately isolates the weakest tool so you fix the broken tool schema, prompt instruction, or implementation rather than guessing at top-level prompt tweaks.

### Fixed vs. Adaptive Rubrics at a Glance

| Evaluation Strategy | Best Use Case | Primary Advantage | Core Risk |
|---|---|---|---|
| **Fixed Rubric** | Narrow, high-stakes workflows requiring longitudinal comparison | High auditability, consistent release-over-release tracking, autorater-friendly | Rigid; fails to scale across broad, open-ended task variety |
| **Adaptive Rubric (+ Meta-Rubric)** | Open-ended assistants, creative outputs, internal tool malfunction triage | Infinite task flexibility and fast component-level failure isolation | Inconsistent rubric quality; unsuited to blind global averaging |

In [adaptive_rubrics.py](adaptive_rubrics.py), `recommend_rubric_type` encodes this decision rule explicitly: choose `"adaptive_with_meta_rubric"` whenever `internal_tool_triage` is needed, or whenever `open_ended_variety` is high without `strict_longitudinal_tracking`; otherwise choose `"fixed"`.

---

## 2. Three Core Risks of Adaptive Rubrics

Generating rubrics dynamically shifts risk from *manual authoring effort* to *rubric quality control*:

1. **Lack of auditability:** Ephemeral per-query rubrics exist only for a single prompt or trace. Because they are not curated beforehand, teams cannot easily run iterative subject-matter expert (SME) refinement or traditional human inter-rater agreement studies on the criteria themselves.
2. **Unpredictability and inconsistency:** Without a guardrail, a rubric generator can emit criteria that are:
   - **Too narrow** (for example, a single vague rule) or **too broad** (bloated checklists),
   - **Off-scale** (drifting away from a consistent `1..5` scoring range),
   - **Prompt-agnostic** (ignoring the actual domain intent of the request), or
   - **Nonsensical / overly vague** (for example, `"good vibes"`, `"vibes match universe"`, or `"high-quality output"`).
3. **Misleading aggregate metrics:** Averaging adaptive scores across unrelated domains—such as blending a `4.9` in `poetry` with a `2.2` in `legal_brief`—produces a single global mean that conceals severe failures in legal reasoning. Trying to force full cross-domain comparability by rewriting criteria into generic umbrella labels (*"follows directions"*) destroys the very specificity adaptive rubrics were introduced to provide.

---

## 3. Mitigation Strategy: Deterministic Guardrails Outside the Generator

Because a rubric generator cannot reliably audit its own output, two deterministic guardrails sit outside the generator and judge:

### Guardrail 1: The Fixed Meta-Rubric Gate

Before any candidate response or tool call is scored—or before any score is accepted into evaluation results—an unchanging **fixed meta-rubric** audits the generated rubric itself. In `FixedMetaRubric.audit` ([adaptive_rubrics.py](adaptive_rubrics.py)), every `GeneratedRubric` must pass four deterministic checks:

1. **Standardized scale bounds:** `scale_min == 1` and `scale_max == 5` (`non_standard_scale` if violated).
2. **Bounded criteria count (`2..5`):** Rejects fewer than 2 criteria (`too_narrow_criteria_count`) or more than 5 criteria (`too_broad_criteria_count`).
3. **Zero vague or nonsensical phrases:** Rejects criteria containing prohibited filler phrases such as `"good vibes"`, `"high-quality output"`, `"follows directions"`, or `"vibes match"` (`vague_or_nonsensical_criterion:<phrase>`).
4. **Domain and prompt-intent alignment:** Verifies that generated operational rules include domain-relevant cues matching the task domain (`missing_domain_alignment` / `rubric_ignores_prompt_intent`).

If the meta-rubric rejects a generated rubric, `AdaptiveEvaluationPipeline.evaluate_with_rubric` raises a `ValueError` instead of recording a tainted score. In a live LLM loop, that rejection triggers rubric regeneration before grading proceeds.

### Guardrail 2: Domain-Stratified and Per-Tool Reporting

Once scores pass the meta-rubric gate, `AdaptiveEvaluationPipeline.aggregate_scores` avoids collapsing incompatible rubrics into one number:

- **Stratified mode (`stratify_by_domain=True`, default):** Reports separate mean scores per `domain` (`by_domain`) and ranks internal components ascending by score (`weakest_tools`) so failing tools surface at index `0`.
- **Naive unstratified mode (`stratify_by_domain=False`):** Still computes per-domain means and `weakest_tools`, but explicitly emits a `misleading_aggregation` warning whenever `naive_global_mean` blends scores from more than one domain.

---

## Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Input["Heterogeneous Input Query / Tool Trace"] --> Gen["Adaptive Rubric Generator<br/>Tailored Criteria + Standardized 1..5 Scale"]
    Gen --> Meta{"Fixed Meta-Rubric Auditor<br/>Intent Fit / Specificity / No Nonsense / Scale"}
    Meta -->|Fail| Reject["Reject / Regenerate Rubric"] --> Gen
    Meta -->|Pass| Score["Score Candidate Output or Tool Call"]
    Score --> Agg{"Aggregate Mode"}
    Agg -->|Naive Global Across Domains| Warn["Misleading Blend Warning"]
    Agg -->|Domain-Stratified / Per-Tool| Report["Actionable Component & Domain Report"]
```

Follow the lesson artifacts from specification to verification:

1. **Specification ([specs/adaptive-rubrics.md](specs/adaptive-rubrics.md)):**
   Defines the SDD background, visual architecture, pinned dependencies (`Python >=3.11`), component contracts, and the five Gherkin acceptance scenarios covering tailored generation, meta-rubric rejection, cross-domain aggregation warnings, tool malfunction isolation, and strategy selection.
2. **Core Implementation ([adaptive_rubrics.py](adaptive_rubrics.py)):**
   - `recommend_rubric_type`: Selects `"fixed"` vs. `"adaptive_with_meta_rubric"`.
   - `AdaptiveCriterion`, `GeneratedRubric`, and `ScoredAdaptiveEval`: Immutable dataclasses modeling criteria, bounded `1..5` rubrics, and scored evaluations (with optional `component_name` for tool-level triage).
   - `FixedMetaRubric`: Audits scale bounds, `2..5` criteria count, banned vague phrases, and domain cue alignment.
   - `AdaptiveRubricGenerator`: Generates domain-tailored rubrics (`generate_for_query`) and internal tool-trace rubrics (`generate_for_tool_call`).
   - `AdaptiveEvaluationPipeline`: Enforces `FixedMetaRubric.audit` on every `evaluate_with_rubric` call and computes domain-stratified plus weakest-tool reports in `aggregate_scores`.
3. **End-to-End Demo ([adaptive_rubrics_demo.py](adaptive_rubrics_demo.py)):**
   Exercises strategy recommendations, demonstrates `FixedMetaRubric` rejecting a malformed single-criterion `"good vibes"` rubric, scores valid rubrics across `poetry`, `code_debug`, and `legal_brief`, isolates `tax_calculator` (`1.9`) below `order_lookup` (`4.8`), and contrasts stratified reporting against a naive global blend (`3.66` with a `misleading_aggregation` warning).
4. **Offline Verification Suite ([tests/test_adaptive_rubrics.py](tests/test_adaptive_rubrics.py)):**
   Maps unit tests 1-to-1 to all five Gherkin scenarios in [specs/adaptive-rubrics.md](specs/adaptive-rubrics.md) plus a demo smoke test, running completely offline with Python's standard library.

---

## Local Verification

Run all commands from inside this lesson directory (`10_Create adaptive rubrics`):

```powershell
python -m unittest discover -s tests -v
python adaptive_rubrics_demo.py
```

- `python -m unittest discover -s tests -v` runs all 6 offline tests in [tests/test_adaptive_rubrics.py](tests/test_adaptive_rubrics.py) with no network calls or API keys.
- `python adaptive_rubrics_demo.py` prints a JSON report showing recommended strategies, generated criteria names, meta-rubric rejection codes, `stratified_domain_scores`, `weakest_tool_identified`, `naive_blend_mean`, and `naive_blend_warnings`.

---

## Applying These Principles From Scratch in Any New Project

Use this checklist whenever you introduce adaptive rubrics into a new generative or agentic system:

1. **Decide whether adaptive rubrics are justified first:**
   - Keep a **fixed rubric** if your workflow is narrow, compliance-bound, and requires strict apples-to-apples longitudinal tracking across releases.
   - Adopt **adaptive rubrics** when inputs span diverse open-ended tasks or when you need per-tool diagnostic rubrics during hill climbing.
2. **Define a deterministic Fixed Meta-Rubric before generating any rubrics:**
   - Lock a standardized numeric scale (such as `1..5` or pass/fail claim fractions).
   - Bound the criteria count (for example, `2..5` criteria per case) so rubrics are neither single-line rubber stamps nor noisy checklists.
   - Maintain a reject list for vague filler phrases (*"high quality"*, *"follows directions"*, *"good vibes"*) and require prompt/domain-specific terms in every operational rule.
3. **Gate the grading pipeline:**
   - Reject and regenerate any rubric that fails the meta-rubric audit before passing it to an LLM judge or human reviewer.
   - If you use `agents-cli eval`, store validated per-case criteria in each dataset case's `rubric_groups` field so single-turn adaptive metrics (or a custom local judge for multi-turn traces) evaluate each case against its audited criteria.
4. **Instrument internal tool calls for hill climbing:**
   - Tag internal trace evaluations with a component identifier (for example, `component_name="tax_calculator"`) and generate tool-specific criteria covering parameter validity and downstream output handling.
   - Rank components ascending by mean score after each iteration to focus fixes on the weakest tool.
5. **Enforce domain-stratified reporting:**
   - Group and report mean scores separately by task domain (`poetry`, `code_debug`, `legal_brief`, `tool_call`).
   - Treat any unstratified global average across heterogeneous domains as a red flag—emit an explicit warning rather than letting high scores in easy domains hide regressions in critical ones.
