# Author and Reuse Custom Metrics

## Purpose of This Document

Predefined evaluation metrics cover general agent behaviors such as task success, trajectory quality, grounding, and safety, but real-world agents enforce business and engineering rules that generic metrics miss—such as maintaining a calm, constructive tone during a high-severity outage or guaranteeing that a tool returned required JSON fields.

**The purpose of this document** is to explain *why* custom metrics split into **Custom LLM** and **Custom code** metrics, *how* a shared **Metric Registry** enables identical evaluation across offline experiments and online monitors, and *why* evolving metrics requires **safe duplication** rather than in-place edits. It then walks through the working offline implementation and test suite inside this lesson directory.

## What This Document Covers

1. **Custom LLM vs. Custom Code Metrics:** The decision rule for choosing deterministic Python checks over LLM judges, starting Custom LLM rubrics from a **Sample** template, and mixing both metric types in one evaluation.
2. **Registry Reuse Across Offline and Online Targets:** Why defining a metric once in the **Metric Registry** eliminates drift between pre-release experiments and production monitors.
3. **Safe Metric Duplication vs. In-Place Mutation:** Protecting historical experiment baselines and active online monitors by duplicating metrics into new variants.
4. **Architecture & End-to-End Walkthrough:** Connecting these concepts to [`specs/custom_metrics_registry.md`](specs/custom_metrics_registry.md), [`custom_metrics_authoring.py`](custom_metrics_authoring.py), [`custom_metrics_demo.py`](custom_metrics_demo.py), and [`tests/test_custom_metrics_authoring.py`](tests/test_custom_metrics_authoring.py).
5. **Local Verification:** Running the offline `unittest` suite and demo script.
6. **Applying These Principles From Scratch in Any New Project:** Practical steps to author, register, reuse, and version custom metrics in any codebase or `agents-cli` evaluation workflow.

---

## 1. Custom LLM vs. Custom Code Metrics

When built-in metrics do not capture a domain rule, you author a custom metric (in the console under **Metrics tab > New metric**, or in `eval_config.yaml` when using `agents-cli`). Choosing the right grading mechanism first keeps evaluations fast, deterministic, and trustworthy:

| Metric Type | Grading Mechanism | Best Fit | Example |
| :--- | :--- | :--- | :--- |
| **Custom LLM metric** | Judge model evaluates against a rubric | Subjective criteria requiring judgment | Calm, professional support tone under customer pressure |
| **Custom code metric** | Deterministic Python check | Objective, repeatable pass/fail logic | Verifying a tool returned required structured JSON fields (`ticket_id`, `status`) |

### The Decision Rule: Deterministic Code First, LLM Judges for Judgment Calls

Always pick a **Custom code metric** whenever a deterministic Python check can verify the answer; reserve judge models strictly for subjective judgment calls. Using an LLM judge to check whether a JSON dictionary contains `"ticket_id"` and `"status"` wastes latency, introduces sampling variance, and costs tokens on a rule Python checks with `100%` precision (`recommend_custom_metric_kind` in [`custom_metrics_authoring.py`](custom_metrics_authoring.py)).

Both metric types **mix freely in a single evaluation run**. A single trace sample can be graded simultaneously by a `CustomCodeMetric` checking tool output keys and a `CustomLLMMetric` grading support tone.

### Bootstrapping Subjective Rubrics With a Sample Template

Writing a judge rubric from scratch often produces vague prompts that score inconsistently. In the console workflow, starting from the **Sample** rubric template gives you a proven structure to customize:
- **Instruction:** Clear grading guidance telling the judge what to evaluate.
- **Named criteria:** Explicit dimensions (for example, `"Calm Professionalism Under Pressure"`).
- **Rating-score ladder:** Concrete behavioral anchors across score levels (for example, `1` for hostile/defensive, `3` for neutral/adequate, `5` for calm, empathetic, and thoroughly professional).

In [`custom_metrics_authoring.py`](custom_metrics_authoring.py), `CustomLLMMetric.from_sample_template()` models this starter workflow and normalizes the 1–5 rating onto a `0.0–1.0` scale alongside `CustomCodeMetric`'s binary `0.0` / `1.0` output so mixed metrics share comparable normalized scores.

---

## 2. Registry Reuse Across Offline and Online Targets

Teams often write one set of checks for pre-release notebooks or CI tests and a completely different set of alerts for live production traffic. When those definitions diverge, an agent can pass offline evaluation and still trigger production alerts—or vice versa.

A central **Metric Registry** (`ReusableMetricRegistry` in [`custom_metrics_authoring.py`](custom_metrics_authoring.py)) solves this with **define once, reuse everywhere**:
- Register each `CustomLLMMetric` or `CustomCodeMetric` once under a unique name.
- Select the exact same registered metric names in **offline evaluations** (pre-release experiments over curated datasets) and **online monitors** (continuous grading of live production traces).
- Because both targets execute the identical metric definition (`registry.evaluate("offline_exp_1", ...)` and `registry.evaluate("online_mon_prod", ...)`), offline and online scores remain directly comparable.

---

## 3. Safe Metric Duplication vs. In-Place Mutation

Once a registered metric is attached to an offline experiment or a scheduled online monitor, modifying its rubric or pass/fail check **in place** silently invalidates historical trend lines and can break active monitors mid-run.

Instead, enforce an immutable-when-referenced rule:
- **Block in-place edits on active metrics:** `ReusableMetricRegistry.update_in_place()` raises `RuntimeError` whenever `_dependents[metric_name]` records any experiment or monitor referencing that metric.
- **Create variants via Duplicate:** `ReusableMetricRegistry.duplicate_metric(source_name, new_name, **edits)` clones the existing metric under a new variant name (such as `"support_tone_v2"`), applies the new criteria or instructions to the clone, and leaves the original metric and all active monitors undisturbed.

---

## 4. Architecture & End-to-End Walkthrough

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

Walk through the lesson files from specification to tests:

1. **Specification ([`specs/custom_metrics_registry.md`](specs/custom_metrics_registry.md)):** Captures the SDD rationale, Mermaid architecture, pinned Python runtime and scoring defaults, component contracts, invariants, and five Gherkin acceptance scenarios.
2. **Core Implementation ([`custom_metrics_authoring.py`](custom_metrics_authoring.py)):**
   - `recommend_custom_metric_kind(*, verifiable_in_code)` returns `"custom_code"` for deterministic checks and `"custom_llm"` for judgment calls.
   - `TraceSample` stores `sample_id`, `user_prompt`, `agent_reply`, and `tool_output`.
   - `CustomLLMMetric.from_sample_template()` creates an editable rubric with `criteria`, `instruction`, `rating_ladder`, and deterministic offline `judge_fn` scoring (`rating` `1–5`, `normalized_score` `0.0–1.0`).
   - `CustomCodeMetric` runs deterministic `check_fn(sample)` assertions and emits `passed` (`bool`) and `normalized_score` (`1.0` or `0.0`).
   - `ReusableMetricRegistry` implements `register()`, `attach_target()`, `update_in_place()` (raising `RuntimeError` when dependents exist), `duplicate_metric()`, and `evaluate()` for consistent mixed execution across offline and online targets.
3. **Runnable Demo ([`custom_metrics_demo.py`](custom_metrics_demo.py)):** `run_demo()` recommends `"custom_llm"` for tone and `"custom_code"` for tool schema, builds `"support_tone"` from `from_sample_template()` and `"structured_tool_result"` as a `CustomCodeMetric`, runs both across `"offline_exp_1"` and `"online_mon_prod"` with identical scores (`online_monitor_parity: true`), verifies that `update_in_place()` raises `RuntimeError`, and duplicates `"support_tone"` into `"support_tone_v2"` with expanded criteria.
4. **Offline Unit Tests ([`tests/test_custom_metrics_authoring.py`](tests/test_custom_metrics_authoring.py)):** `TestCustomMetricsAuthoring` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run the offline test suite and demo script from inside this lesson directory:

```powershell
python -m unittest discover -s tests -v
python custom_metrics_demo.py
```

Observed verification behavior:
- `python -m unittest discover -s tests -v` runs all 6 tests in `TestCustomMetricsAuthoring` and exits with `OK`.
- `python custom_metrics_demo.py` prints JSON showing:
  - `recommended_kinds`: `{"tone": "custom_llm", "tool_schema": "custom_code"}`
  - `offline_eval`: `"support_tone"` (`rating: 5`, `normalized_score: 1.0`) and `"structured_tool_result"` (`passed: true`, `normalized_score: 1.0`)
  - `online_monitor_parity: true`
  - `in_place_mutation_blocked: true`
  - `duplicated_variant_criteria`: `["Calm Professionalism Under Pressure", "Clarity"]`

---

## 6. Applying These Principles From Scratch in Any New Project

To design, reuse, and safely evolve custom metrics in a new agentic project (including `agents-cli` projects configured with `eval_config.yaml`):

1. **Apply the Code-First Decision Rule:** List every domain quality requirement and split objective rules (schema keys, status codes, turn counts, regex/format rules) into Python code metrics (`CustomCodeMetric`, or `custom_function` / `custom_function_file` in `eval_config.yaml`) and reserve LLM judges (`CustomLLMMetric`, or `prompt_template` in `eval_config.yaml`) strictly for subjective judgment.
2. **Start Judges From Structured Rubrics:** Define explicit instructions, named criteria, and concrete scoring anchors (or pass/fail claims with `judge_model_sampling_count` in `eval_config.yaml`) rather than open-ended "rate 1–5" prompts.
3. **Centralize Definitions in One Registry or Pool:** Store metric definitions in one shared module or `custom_metrics` pool in `eval_config.yaml`, then select subsets via `metrics_to_run` across offline CI runs (`agents-cli eval run`) and production monitoring so both use identical logic.
4. **Version by Duplicating, Never Overwriting:** Whenever an existing metric is referenced by baseline evaluations or live monitors, clone it under a new versioned name (for example, `support_tone_v2`) instead of editing the active metric in place.
5. **Gate Releases With Mixed Metrics:** Combine deterministic code metrics and subjective LLM metrics with explicit pass bars (`thresholds` or `--fail-under METRIC=SCORE` in `agents-cli eval run`) so neither silent schema breakage nor tone degradation slips into production.
