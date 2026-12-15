# Spec: Rubric Linting, Operational Refinement, and Severity-Weighted Agreement

## Architecture

```mermaid
flowchart TB
    Draft[1. Pilot Rubric Draft\nSME + Dev + PM] --> Lint[Static Rubric Linter\nBinary / Vague / Missing Anchors / Munging / Overlap]
    Lint -->|Issues Found| Fix[5. Rewrite Criteria & Add Anchors] --> Draft
    Lint -->|Clean Spec| Naive[2. Naive Expert Test Batch]
    Naive --> Diag[3. Severity & Bias Analyzer\nQuadratic Kappa + Rater Bias + Prevalence]
    Diag -->|Low QWK| Fix
    Diag -->|High QWK| Scale[4. Approved for Scale Annotation]
```

## Scenarios

```gherkin
Feature: Rubric Design Validation, Anti-Pattern Linting, and Iteration Loop

  Scenario: Static rubric linter flags binary scales, vague wording, missing anchors, munging, and duplication
    Given the lesson's naive binary rubric plus an intermediate munged rubric combining "Conciseness and relevance" and cross-bleeding "factually accurate" into "Completeness"
    When lint_rubric inspects both rubrics
    Then findings report "binary_scale_too_rigid", "vague_subjective_wording", "missing_concrete_anchors", "criterion_munging", and "cross_criterion_duplication"

  Scenario: Well-defined un-munged graduated rubric with concrete anchors passes zero-lint validation
    Given a rubric separating Factual Accuracy, Completeness, Conciseness, Relevance, and Empathy into 1/3/5 graduated scales with concrete transcript anchors
    When lint_rubric validates it
    Then zero lint issues are emitted

  Scenario: Enforcing SME ownership on pilot drafting and naive-annotator independence during calibration
    Given a rubric authored by "sme-alice"
    When calibrating agreement using "sme-alice" as a rater OR validating initial draft without SME/PM oversight
    Then ValueError blocks self-validation and non-expert initial delegation

  Scenario: Quadratic weighted agreement penalizes 1-vs-5 disagreements far more than 4-vs-5
    Given rater pair P_minor differing by (4 vs 5) on two items and rater pair P_severe differing by (1 vs 5) on two items with identical 60% percent agreement
    When SeverityAwareAgreementAnalyzer computes Quadratic Weighted Kappa
    Then P_minor achieves high QWK while P_severe collapses sharply
    And individual lenient/harsh rater means plus middle-score commonality are reported

  Scenario: Running the 5-step rubric iteration loop from low agreement to scale-up approval
    Given pilot round 1 failing QWK < 0.70 due to ambiguous rubric wording
    When rubric is refined and re-rated in pilot round 2 achieving QWK >= 0.75
    Then run_rubric_iteration_step approves transition to Step 4 full-scale annotation
```
