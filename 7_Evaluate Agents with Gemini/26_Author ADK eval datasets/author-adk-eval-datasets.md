# Author ADK Eval Datasets

## Purpose of This Document

Writing assertions in prose does not stop regressions—expected agent behavior has to be captured as structured data you can version, diff, and re-run on demand. This guide explains **why ADK separates fast unbilled `*.test.json` unit files from multi-session `*.evalset.json` integration suites**, breaks down the **shared Pydantic eval case schema** (`eval_id`, `Invocations`, `user_content`, `intermediate_data.tool_uses`, `final_response`), shows the fastest **session-first authoring workflow via `adk web`**, and explains how ADK evalsets bridge to **`agents-cli eval`** datasets.

## What This Document Covers

1. **Test Files (`*.test.json`) vs. Evalset Files (`*.evalset.json`):** Choosing the right file type by cadence, scope, and billing.
2. **The Shared Eval Case Schema:** Understanding `eval_cases`, `eval_id`, `Invocations`, `user_content`, `intermediate_data`, `intermediate_responses`, and `final_response`.
3. **Session-First Authoring in the ADK Web UI (`adk web`):** Turning a live working conversation into a saved regression case and refining its expectations.
4. **Bridging ADK Evalsets to `agents-cli eval` (`google-agents-cli-adk-code` & `google-agents-cli-eval`):** Mapping `*.evalset.json` cases cleanly into `EvaluationDataset` format.
5. **Applying These Principles From Scratch in Any New Project:** Building fast inner-loop checks alongside maintainable multi-turn integration suites.

---

## 1. Test Files (`*.test.json`) vs. Evalset Files (`*.evalset.json`)

ADK stores expected agent behavior in two complementary JSON file formats designed for different engineering cadences:

| Dimension | Test File (`*.test.json`) | Evalset File (`*.evalset.json`) |
| :--- | :--- | :--- |
| **Scope** | Holds a **single session**. | Holds **multiple longer multi-turn sessions**. |
| **Execution Engine** | Runs locally as a **fast unit test**. | Runs against the **managed Gen AI evaluation service**. |
| **Billing Impact** | **Zero billing** (no managed eval service calls). | Uses managed Gemini evaluation resources. |
| **Best Cadence** | Tight **inner development loop** (run on every local edit or commit). | **Integration / pre-release cadence** for broad multi-turn coverage. |

Because both file types share one common data schema, converting a local unit session into part of a broader integration evalset requires zero format translation inside ADK.

---

## 2. Anatomy of the Shared Eval Case Schema

Both `*.test.json` and `*.evalset.json` obey the exact same Pydantic structure:

```mermaid
flowchart TB
    Set["Eval Set File\n(*.test.json OR *.evalset.json)"] --> Cases["eval_cases[]\nArray of Scenarios"]
    Cases --> Case["Eval Case (eval_id)\nMulti-Turn Conversation"]
    Case --> Inv["Invocation (invocation_id)\nOne Ordered Turn"]
    Inv --> U["user_content\n(Query sent to agent)"]
    Inv --> IT["intermediate_data.tool_uses\n(Expected ordered tool trajectory)"]
    Inv --> IR["intermediate_responses\n(Optional sub-agent outputs)"]
    Inv --> FR["final_response\n(Expected reference answer)"]
```

An indicative single invocation inside an eval case looks like this:

```json
{
  "invocation_id": "inv-1",
  "user_content": {
    "role": "user",
    "parts": [{"text": "My VM won't start."}]
  },
  "final_response": {
    "role": "model",
    "parts": [{"text": "I've opened a ticket and escalated to compute support."}]
  },
  "intermediate_data": {
    "tool_uses": [
      {"name": "check_status", "args": {"resource": "vm-01"}}
    ]
  }
}
```

Understanding each field lets you tweak exact expectations without re-recording a whole session:
- **`eval_id`:** Human-readable identifier naming the scenario (such as `VM_instance_wont_start`).
- **`user_content`:** Exact prompt payload sent for that turn.
- **`intermediate_data.tool_uses`:** Ordered expected tool invocations (`name` + `args`) verifying the agent's action trajectory.
- **`intermediate_responses` *(optional)*:** Records outputs produced by sub-agents in multi-agent flows.
- **`final_response`:** Ground-truth response expected at the end of the turn.

---

## 3. Fast Authoring: Capture Real Sessions in the ADK Web UI

Hand-writing nested `parts` JSON slows down authoring and introduces formatting mistakes. The fastest workflow records a working session and refines only the fields you want to tighten:

1. Start the ADK web UI pointed at your agents directory:
   ```bash
   adk web <your-agents-dir>
   ```
2. Chat with your agent until it selects the right tools and gives the exact answer you want.
3. Open the **`Eval` tab** in the web UI, create or select an eval set, and click **`Add current session`** to save that working conversation as a named case (for example, `VM_instance_wont_start`).
4. Inspect and edit the exported JSON case directly if you want stricter `tool_uses` arguments or cleaner `final_response` phrasing.

---

## 4. Porting ADK Evalsets to `agents-cli eval` (`google-agents-cli-adk-code`)

If your project runs evaluations with **`agents-cli eval`**, note one critical interoperability detail: **`agents-cli eval` does not directly read ADK `*.evalset.json` or `test_config.json` files**—it reads the Gemini Platform `EvaluationDataset` format (`eval_case_id`, `prompt` or `agent_data.turns`, `reference`, `rubric_groups`).

To port cases cleanly while keeping your original ADK `*.evalset.json` untouched:
- Map `eval_id` → `eval_case_id`.
- For single-invocation cases, map `user_content` → `prompt` and `final_response` → `reference.response` (keep `reference` only when using a metric that reads it, such as `final_response_match` or `custom_response_quality`).
- For multi-invocation cases, populate `agent_data.turns` with one turn per invocation (`user_content` authored by `"user"`, `final_response` authored by your agent directory name, ending the final turn on the last `user_content`).
- Grade tool behavior semantically with **`multi_turn_tool_use_quality`** rather than asserting a brittle fixed `tool_uses` order when porting into `agents-cli eval`.
- Verify your ADK `App` `name` equals the agent directory basename (e.g., `name="app"` for `app/`), or `agents-cli eval` will fail with `"Session not found"`.

---

## 5. Applying These Principles From Scratch in Any New Project

To build clean, fast, maintainable agent datasets in any new project:

1. **Split Inner-Loop vs. Integration Datasets Early:** Use unbilled `*.test.json` single-session checks on every edit and reserve multi-session `*.evalset.json` / managed eval runs for integration and pre-release gates.
2. **Author From Working `adk web` Sessions First:** Capture verified conversations via `Add current session` instead of hand-typing JSON boilerplate, then refine expectations surgically.
3. **Assert Both Tool Trajectory and Final Answer:** Populate `intermediate_data.tool_uses` alongside `final_response` so fluent replies that skipped required tool calls never pass silently.
4. **Keep Test Cases Independent of Shared User State:** Ensure eval cases don't leak persistent state or files into sibling cases during concurrent runs (`eval-cli-user`), running cross-session memory cases sequentially (`--concurrency 1`).
5. **Version Datasets Alongside Code & Configs:** Keep your eval sets, rubrics, and `test_config.json` / `eval_config.yaml` thresholds checked into Git so quality expectations evolve with every feature.
