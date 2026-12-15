# Spec: Human Computation & Inter-Annotator Agreement

## Architecture

```mermaid
flowchart TB
    Task[Evaluation Need] --> Route[Annotator Router\nSME vs General + Session <= 60m + Duplicate Work]
    Route -->|Generation / Post-Edit| Gold[(Golden Dataset\n& Tool Trajectories)]
    Route -->|Rating: Absolute / SxS / Spans| Raw[Collected Rater Matrix]
    Raw --> IRR{Agreement Check\nCohen's Kappa / Krippendorff's Alpha}
    IRR -->|Low Agreement| FixRubric[Refine Guidelines & Rubric] --> Route
    IRR -->|High Agreement| Consensus[Human Consensus Baseline]
    Consensus --> Gate[Pre-Launch Gateway]
    Consensus --> Cal[Calibrate & Audit Autorater]
```

## Scenarios

```gherkin
Feature: Human Computation Routing, Rating Formats, IRR Metrics, and Calibration

  Scenario: Routing SME vs general annotators with < 60m session cap and post-edit bootstrapping
    Given a high-risk medical domain task requiring duplicate review
    When AnnotatorScheduler routes a 75-minute session or general annotators
    Then ValueError / PermissionError enforces <= 60 minute cap and SME expertise
    When valid SME post-edits correct 1 of 4 drafts cleanly
    Then correction_rate equals 0.25 and edited drafts bootstrap a 4-item golden dataset

  Scenario: Comparing Absolute vs Relative (SxS) comparisons exposing false SxS winners and ties
    Given two model outputs that both contain factual errors scored side-by-side and independently rated 1/5 and 2/5
    When evaluating absolute scores vs relative preference
    Then SxS crowns a winner despite neither meeting quality bar
    And SxS ties emit zero quality signal without absolute rubrics

  Scenario: Exposing the skewed-prevalence trap where raw percent agreement masks low Cohen's Kappa
    Given two raters agreeing 90% overall where 95% of items are "pass" and they disagree on almost every "fail"
    When computing raw percent agreement vs Cohen's Kappa
    Then raw_percent_agreement equals 0.90 while cohens_kappa drops sharply toward 0 (< 0.20)

  Scenario: Computing multi-rater Krippendorff's Alpha with missing annotations for rubric validation
    Given 4 raters scoring 5 items on a 1-5 scale including missing None values
    When computing Krippendorff's Alpha before and after rubric alignment
    Then ambiguous discordant ratings yield alpha < 0.67 triggering rubric revision
    And aligned ratings yield alpha >= 0.80

  Scenario: Calibrating an AI autorater against human golden consensus
    Given human consensus labels and autorater predictions
    When calibrate_autorater evaluates agreement via Cohen's Kappa
    Then unaligned autorater (< 0.70 kappa) is flagged for rubric recalibration while aligned autorater (>= 0.70) passes
```
