# Spec: Custom Metric Authoring, Mixing, Reuse, and Safe Duplication

## 1. Background ("Why")

Predefined evaluation metrics cover common quality dimensions such as task success, trajectory quality, and safety, but production agents routinely enforce domain-specific rules that built-ins cannot capture—such as keeping a calm, constructive tone during high-severity outage escalations or guaranteeing that a tool returns required structured JSON fields.

Authoring custom metrics requires two architectural boundaries:

1. **Deterministic code before LLM judges:** Whenever a rule can be verified objectively in Python (such as checking schema keys, status values, or payload types), a **Custom code metric** delivers fast, zero-cost, repeatable pass/fail grading (`1.0` or `0.0`). **Custom LLM metrics**—bootstrapped from a **Sample** starter rubric containing an instruction, named criteria, and an explicit rating-score ladder—are reserved strictly for subjective judgment calls like empathy or tone under pressure. Both kinds mix freely in a single evaluation run.
2. **Define once in a registry, evolve only via duplication:** Once registered in a **Metric Registry**, the same metric definition can be selected across both **offline experiments** and **online production monitors** without redefining criteria, ensuring parity between pre-release testing and live monitoring. Because existing experiments and scheduled online monitors depend on registered definitions for historical comparability, in-place mutation of an active metric must be blocked; new variants are created safely via **Duplicate** under a new metric name.

## 2. Visual Architecture

```mermaid
flowchart TB
    Need["New Criterion Needed"] --> Decide{"Objective Code Check Possible?"}
    Decide -->|"Yes"| Code["Custom Code Metric\nDeterministic Python Check"]
    Decide -->|"No - Judgment Call"| LLM["Custom LLM Metric\nSample Template -> Rubric + Rating Ladder"]
    Code --> Reg["Metric Registry"]
    LLM --> Reg
    Reg -->|"Mix Both in Single Run"| Offline["Offline Experiment"]
    Reg -->|"Reuse Same Definition"| Monitor["Online Monitor"]
    Reg -->|"Need Variant Without Breaking Runs"| Dup["Duplicate Metric -> New Variant Name"]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library only: `dataclasses`, `typing`, `json`, `unittest`)
- **Offline Metric Scoring Defaults:**
  - `CustomLLMMetric.from_sample_template`: 1–5 rating ladder (`1`, `3`, `5` default anchors), normalized to `0.0–1.0` via `round((rating - 1) / 4.0, 4)`
  - `CustomCodeMetric`: binary deterministic check (`1.0` when `check_fn(sample)` is truthy, `0.0` otherwise)
- **Production ADK Evaluation Context:** Compatible with `google-agents-cli` (`1.18.0`+) `eval_config.yaml` workflows (`custom_metrics` pool with `prompt_template` LLM-judge metrics and `custom_function` / `custom_function_file` Python code metrics selected via `metrics_to_run`) and Vertex Evaluation / Gemini Enterprise console **Metrics tab > New metric** workflows.

## 4. Technical Design

| Component | Role | Contract / Guarantees |
| :--- | :--- | :--- |
| `MetricKind` | Metric type discriminator | `Literal["custom_llm", "custom_code"]`. |
| `recommend_custom_metric_kind(*, verifiable_in_code)` | Metric-kind decision rule | Returns `"custom_code"` when `verifiable_in_code` is `True`; returns `"custom_llm"` when `False`. |
| `TraceSample` | Immutable evaluated turn payload | Frozen dataclass holding `sample_id`, `user_prompt`, `agent_reply`, and `tool_output: dict[str, object]`. |
| `CustomLLMMetric` | Judge-based rubric metric | Frozen dataclass holding `name`, `instruction`, `criteria: tuple[str, ...]`, `rating_ladder: dict[int, str]`, `judge_fn`, and `kind="custom_llm"`. `from_sample_template(...)` generates a starter rubric with default 1/3/5 ladder anchors and deterministic fallback judge for offline tests. `score(sample)` returns `{"metric", "kind", "rating", "normalized_score"}`. |
| `CustomCodeMetric` | Deterministic Python check metric | Frozen dataclass holding `name`, `description`, `check_fn`, and `kind="custom_code"`. `score(sample)` returns `{"metric", "kind", "passed", "normalized_score"}` (`1.0` or `0.0`). |
| `ReusableMetricRegistry` | Central metric registry & executor | `register(metric)` stores a metric by unique `name` (raises `ValueError` on duplicate). `attach_target(metric_name, target_id)` binds an offline experiment or online monitor (`KeyError` if unregistered). `update_in_place(metric_name, **changes)` raises `RuntimeError` if `_dependents[metric_name]` is non-empty. `duplicate_metric(source_name, new_name, **edits)` clones an existing metric under a new unique name with zero dependents. `evaluate(target_id, metric_names, sample)` attaches `target_id` and scores all requested metrics consistently across offline and online targets. |

**Registry & Evaluation Invariants:**
1. All scoring, registry checks, and demo flows execute deterministically offline without live LLM or network credentials.
2. Registering a metric name that already exists raises `ValueError` rather than silently overwriting the definition.
3. Any metric referenced by at least one offline experiment or online monitor (`attach_target` or prior `evaluate`) cannot be modified in place (`update_in_place` raises `RuntimeError`).
4. `duplicate_metric` always leaves the source metric and its active dependents untouched while creating an independent editable variant with an empty dependent set.

## 5. Gherkin Scenarios

```gherkin
Feature: Custom LLM and Code Metric Authoring, Reuse, and Safe Duplication

  Scenario: Objective deterministic checks select Custom Code metrics while subjective checks select Custom LLM
    Given two requirements: verifying JSON keys in tool outputs and grading calm empathy under pressure
    When querying recommend_custom_metric_kind for each criterion
    Then structured tool keys map to custom_code while tone empathy maps to custom_llm

  Scenario: Sample template generates editable starter Custom LLM rubric with named criteria and rating ladder
    Given a caller requesting a Sample starter template for 'support_tone'
    When customizing its instruction and named criteria before registering
    Then the CustomLLMMetric retains an explicit rating-score ladder and customized guidance

  Scenario: Registry mixes Custom Code and Custom LLM metrics seamlessly in one evaluation
    Given a ReusableMetricRegistry holding both a CustomCodeMetric and a CustomLLMMetric
    When evaluating a support trace across both offline and online monitor targets
    Then both targets run the exact same mixed metric definitions cleanly

  Scenario: In-use metrics block in-place mutation and require safe duplication for variants
    Given a registered metric referenced by an active Online monitor
    When attempting to mutate the metric in place vs duplicating it as 'support_tone_v2'
    Then RuntimeError protects the original metric while duplicate_metric creates an editable variant

  Scenario: Custom code metrics fail deterministically when tool payload structure is missing keys
    Given a CustomCodeMetric requiring 'ticket_id' and 'status' keys in tool_output
    When grading valid vs malformed tool responses
    Then malformed payloads deterministically score 0.0 and compliant payloads score 1.0
```
