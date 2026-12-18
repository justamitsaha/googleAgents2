# Examine LLM-Judge Metrics and Managed Eval

## Purpose of This Document

Literal unigram overlap (`response_match_score`) and fixed trajectory matching catch obvious breakage fast, yet valid agent answers often paraphrase phrasing or take reasonable alternate tool paths—and semantic quality, hallucination, and multi-turn safety demand **reasoning**. This guide explains **the three metric execution tiers** (local unbilled reference checks, local LLM-judge calls, and managed Gen AI evaluation service metrics), shows how **`judge_model_options`** stabilizes judge scoring, demonstrates why attaching the **BigQuery Agent Analytics plugin** *before* deployment preserves continuity via `trace_id`, and maps how **build-time ADK evaluation bridges cleanly into the managed Quality Flywheel**.

## What This Document Covers

1. **Three Execution Tiers: Local Reference vs. Local Judge vs. Managed Service:** Knowing what grades wording vs. meaning, and where each family runs.
2. **Configuring Judge Sampling (`judge_model_options`):** Setting `judge_model` and `num_samples` to stabilize semantic checks.
3. **Instrument Before You Deploy (`BigQueryAgentAnalyticsPlugin`):** Carrying consistent `agent_events` and `trace_id` correlation from local runners into Agent Runtime.
4. **Bridging Build-Time ADK Evaluation to Managed Evaluation:** Connecting local pre-deploy gates to the managed `client.evals` Quality Flywheel (and `agents-cli eval` configs).
5. **Applying These Principles From Scratch in Any New Project:** Practical blueprint for layered metrics, consistent telemetry, and end-to-end promotion gates.

---

## 1. Grading Meaning Across Three Metric Tiers

Different evaluation questions belong at different cost and execution tiers:

| Tier & Where It Runs | Metric Family | Representative Metrics | What It Grades |
| :--- | :--- | :--- | :--- |
| **1. On Your Machine *(Free)*** | Reference checks | `tool_trajectory_avg_score`, `response_match_score` | Exact or ordered tool steps (`tool_uses`) and ROUGE-1 word overlap against reference text. |
| **2. On Your Machine *(Calls a Judge Model)*** | Local LLM-judge semantics | `final_response_match_v2`, `rubric_based_final_response_quality_v1`, `rubric_based_tool_use_quality_v1`, `hallucinations_v1` | Whether paraphrased replies mean the right thing, adhere to rubrics, use tools sensibly, and avoid unsupported hallucinations. |
| **3. Gen AI Evaluation Service *(Managed)*** | Multi-turn & safety service | `multi_turn_task_success_v1`, `multi_turn_trajectory_quality_v1`, `multi_turn_tool_use_quality_v1`, `safety_v1` | Full multi-turn conversation outcomes, trajectory quality across turns, and safety compliance. |

### Configuring a Judge Metric (`judge_model_options`)
An indicative configuration specifies both the judge model and **`num_samples`**—repeating the judge evaluation and averaging votes so single-sample judge variance doesn't create noisy test flakes:

```json
{
  "criteria": {
    "final_response_match_v2": {
      "threshold": 0.8,
      "judge_model_options": {
        "judge_model": "gemini-flash-latest",
        "num_samples": 5
      }
    }
  }
}
```

---

## 2. Instrument Before You Deploy (`BigQueryAgentAnalyticsPlugin`)

Build-time evaluation answers whether your current code passes its dataset, yet it leaves no longitudinal audit record across hundreds of local iterations unless events are captured.

Attaching **`BigQueryAgentAnalyticsPlugin`** directly to the runner you test with solves both pre-deploy analysis and post-deploy parity:
- Every local test turn—and later every production turn—streams structured rows into BigQuery **`agent_events`**.
- Because the plugin **travels with the agent** into **Agent Runtime**, traces evaluated by the managed platform (`client.evals`) join cleanly against BigQuery analytics rows on **`trace_id`**.

---

## 3. Bridging Build-Time ADK Evaluation to Managed Evaluation

Together, build-time ADK testing and the managed Gemini platform form **one continuous Quality Flywheel**:

```mermaid
flowchart TB
    subgraph BuildTime["Local Build-Time Loop (ADK / Machine)"]
        Data["*.test.json & *.evalset.json\nDatasets"] --> Judges["Reference Metrics (Free)\n+ Local LLM-Judge Metrics\n+ BigQuery Agent Analytics"]
        Judges --> Gate{"Passes Local\nBuild Gate?"}
    end

    Gate -->|"Passed"| Deploy["Deploy Agent + Analytics Plugin\nto Agent Runtime"]
    Deploy --> Managed

    subgraph Managed["Managed Gemini Platform (client.evals)"]
        Managed["Agent Registry + Scenario Generation\n& User Simulator"] --> OffOn["Managed Offline Evals (multi_turn_* & safety_v1)\n+ LIVE Online Monitors & Drift Alerts"]
        OffOn --> Cluster["Automatic Loss Analysis\n(Failure Clusters) -> Trace Diagnosis"]
        Cluster --> Opt["Optimize Instructions\n-> Re-Verify & Loop Back"]
    end
```

### Practical Alignment With `agents-cli eval` (`google-agents-cli-eval`)
- In `agents-cli eval` (`eval_config.yaml`), specify built-in multi-turn metrics (`multi_turn_task_success`, `multi_turn_trajectory_quality`, `multi_turn_tool_use_quality`) for multi-turn traces—remembering single-turn built-ins (`final_response_quality`, `hallucination`, `safety`, `final_response_match`) return `400` if applied directly to multi-turn traces.
- Use `judge_model_sampling_count` on custom `prompt_template` metrics (mirroring `num_samples` in ADK's `judge_model_options`), and keep custom judge criteria structured as clear pass/fail claims for consistent scoring.

---

## 4. Applying These Principles From Scratch in Any New Project

To combine fast build-time checks cleanly with managed multi-turn evaluation in any new project:

1. **Layer Cheap Reference Checks Under Targeted LLM Judges:** Gate every local edit with unbilled `tool_trajectory_avg_score` / `response_match_score`, reserving semantic `final_response_match_v2`, `hallucinations_v1`, and multi-turn judge suites for nuanced verification and CI.
2. **Stabilize Judge Scoring With Multi-Sample Voting:** Configure `num_samples` (`judge_model_options`) or `judge_model_sampling_count` (`>= 3`–`5`) so stochastic judge phrasing flips don't mask real signal.
3. **Wire `BigQueryAgentAnalyticsPlugin` at Runner Construction Time:** Attach telemetry once to the shared runner so local tests and deployed Agent Runtime sessions emit identically structured `agent_events` linked by `trace_id`.
4. **Match Metric Families to Trace Shape:** Use single-turn metrics for single prompts and `multi_turn_*` metrics for multi-turn conversations, setting explicit `thresholds` on every criterion.
5. **Treat Build-Time + Managed Evals as One Continuous Flywheel:** Require local checks to pass *before* deploying to Agent Runtime, then let LIVE monitors, Failure Clusters, and sanitized production regressions feed straight back into your local build-time datasets.
