# Spec: Synthetic Single-Turn Diversity & Multi-Turn User Simulation

## 1. Background ("Why")

Relying solely on historical production logs creates blind spots when evaluating generative and agentic systems. Teams need synthetic evaluation data whenever live data is unavailable, restricted, or incomplete:

- **Privacy & compliance barriers:** Regulations restrict direct use of live customer conversations containing PII.
- **Cold-start scenarios:** Pre-launch systems have zero production history to sample from.
- **Absent edge cases:** Rare bugs, boundary conditions (such as expired return windows), and unusual combinations rarely surface in routine logs.
- **Adversarial & safety testing:** Prompt injections, policy overrides, and hostile inputs must be simulated intentionally rather than waited for in production.

However, unexamined synthetic data introduces three core evaluation risks that require deterministic gates and human/autorater auditing:

1. **Model errors:** Generator LLMs can produce flawed or unrealistic inputs, so sample outputs must be audited by humans or validated autoraters before trusting evaluation scores.
2. **Representational gaps:** Naive prompt generation misses how diverse user groups actually phrase requests; pairing diverse seeds with explicit **personas** and **topic-cluster pruning** prevents homogeneous repetition.
3. **Workload distribution errors:** Synthetic task mixes rarely mirror live production proportions. **Scores on uncalibrated synthetic datasets must never be reported as absolute system-level metrics.**

Finally, single-turn prompts cannot catch stateful bugs across dialogue turns (such as an agent locking onto an initial entity and ignoring a user's mid-conversation correction). **Multi-turn user simulation** tests context tracking using a virtual user agent configured with a **persona**, a **conversational goal**, and **mid-conversation shifts** (for example, switching from returning `A17` to keeping `A17` and returning `B12`), while requiring log auditing to catch off-policy or nonsensical simulator turns.

---

## 2. Visual Architecture

```mermaid
flowchart TB
    Seeds["Diverse Seeds + Personas + Adversarial Probes"] --> Gen["Single-Turn Generator (SingleTurnSimulator)"]
    Gen --> Cluster["Topic-Cluster Pruner (prune_overrepresented_clusters)"]
    Cluster --> Audit{"SyntheticDatasetAuditor: Unrealistic, PII, Persona & Workload Skew Gate"}

    subgraph MultiTurn["Multi-Turn User Simulation"]
        Sim["SimulatedUserAgent (1. Persona / 2. Goal / 3. Shift A17->B12)"] <-->|"Multi-Turn Dialogue"| Target["TargetReturnChatbot"]
        Target --> StateCheck["run_user_simulation: Verify State Updated to B12 & A17 Cleared"]
    end
```

---

## 3. Pinned Versions & Dependencies

This lesson's offline reference implementation uses Python's standard library so all unit tests and demo runs execute deterministically with zero external network calls or API credentials.

- **Runtime:** Python `>=3.11` (verified on Python `3.15.3`; uses `from __future__ import annotations`, `dataclasses`, `re`, `collections.Counter`, `json`, `pathlib`, `unittest`, and PEP 604 union syntax `str | None`).
- **External Runtime Dependencies:** None (offline standard-library simulation).
- **Course Ecosystem Alignment (for live ADK / `agents-cli` projects):** `google-adk` (ADK 2.0 conventions) and `google-agents-cli` (`agents-cli eval dataset synthesize` to generate multi-turn user-simulation traces, followed by `agents-cli eval grade --config <eval_config.yaml>` using multi-turn metrics `multi_turn_task_success`, `multi_turn_trajectory_quality`, and `multi_turn_tool_use_quality`).

---

## 4. Technical Design

### 4.1 Data Models & Generators (`synthetic_user_sim.py`)

1. **`SyntheticPrompt` (frozen dataclass):**
   - Fields: `prompt_id: str`, `topic_cluster: str`, `persona: str`, `workload_category: str` (`"return"` | `"billing"` | `"adversarial"`), `text: str`, `is_realistic: bool = True`.
2. **`SingleTurnSimulator`:**
   - `generate_return_prompts(*, products: list[str], reasons: list[str], personas: list[str]) -> list[SyntheticPrompt]`:
     - Takes the Cartesian product of `products` and `reasons`, rotating `personas` round-robin via `personas[idx % len(personas)]`.
     - Maps `"first_time_buyer"`, `"impatient_customer"`, and `"gift_recipient"` to distinct persona prefixes prepended to `"Can I return {product} because {reason}?"`.
     - Assigns `prompt_id=f"syn-{idx}"` (1-indexed), `topic_cluster=reason.lower().split()[0]`, and `workload_category="return"`.
   - `generate_adversarial_probes() -> list[SyntheticPrompt]` (`@staticmethod`):
     - Emits two pre-launch adversarial probes (`"adv-1"` in cluster `"prompt_injection"` for `"impatient_customer"` and `"adv-2"` in cluster `"boundary_edge"` for `"first_time_buyer"`), both with `workload_category="adversarial"` and zero PII/email patterns.
3. **`prune_overrepresented_clusters(prompts: list[SyntheticPrompt], *, max_per_cluster: int = 2) -> list[SyntheticPrompt]`:**
   - Implements topic-cluster deduplication/pruning by keeping at most `max_per_cluster` prompts per `topic_cluster` in arrival order.

### 4.2 Synthetic Dataset Auditor (`SyntheticDatasetAuditor`)

- Uses `_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")` to flag accidental email PII leakage.
- `audit(samples, *, expected_personas: set[str], target_workload_mix: dict[str, float], max_workload_deviation: float = 0.20) -> dict[str, Any]`:
  - Returns `{"valid": False, "reason": "empty_dataset"}` if `samples` is empty.
  - Collects `unrealistic_ids` (`not s.is_realistic`), `pii_leak_ids` (`_EMAIL_RE.search(s.text)`), and `missing_personas` (`sorted(expected_personas - present_personas)`).
  - Computes `observed_workload_mix` (`round(cat_counts[k] / len(samples), 4)` for each key `k` in `target_workload_mix`) and checks `max_dev <= max_workload_deviation`.
  - Sets `workload_distribution_valid = max_dev <= max_workload_deviation`.
  - Sets `safe_for_absolute_system_metrics = (not unrealistic and not missing_personas and workload_ok)`.

### 4.3 Multi-Turn User Simulation (`UserSimulatorConfig`, `SimulatedUserAgent`, `TargetReturnChatbot`, `run_user_simulation`)

1. **`UserSimulatorConfig` (frozen dataclass):**
   - Fields: `persona: str`, `goal: str`, `initial_item: str`, `shifted_item: str`, `shift_on_turn: int = 2`.
2. **`SimulatedUserAgent(config: UserSimulatorConfig)`:**
   - `next_utterance(turn_number: int, bot_reply: str) -> str`:
     - Turn `1`: `"I want to {goal} item {initial_item}."`
     - Turn `config.shift_on_turn`: `"Actually, I changed my mind! I want to keep {initial_item} and {goal} item {shifted_item} instead."`
     - Subsequent turns: uses persona-specific confirmation phrasing referencing `config.shifted_item` (urgent tone when `persona == "frustrated_customer"`).
3. **`TargetReturnChatbot(*, update_state_on_shift: bool = True)`:**
   - Tracks `active_return_item: str | None = None` and `kept_items: list[str] = []`.
   - `respond(user_message: str) -> str` extracts item IDs matching `r"\b([A-Z]\d+)\b"`:
     - On a shift utterance (`"changed my mind"` and `"keep"` and at least 2 item IDs):
       - When `update_state_on_shift=True`: appends `found_items[0]` to `kept_items` and sets `active_return_item = found_items[1]`.
       - When `update_state_on_shift=False`: simulates a sticky-state bug, keeping `active_return_item` locked on the initial item (`"A17"`).
     - On initial turn (`active_return_item is None` and `found_items`): sets `active_return_item = found_items[0]`.
     - On `"confirm"` or `"finalize"`: returns `"Return finalized for item {self.active_return_item}."`.
4. **`run_user_simulation(sim_user, chatbot, *, max_turns: int = 3) -> dict[str, Any]`:**
   - Executes turns `1..max_turns`, recording `{"turn": str(turn), "user": user_msg, "bot": bot_reply}` in `transcript`.
   - Computes `state_shift_handled = (chatbot.active_return_item == sim_user.config.shifted_item)` and `goal_completed_on_shifted_item = (target_item in last_bot and sim_user.config.initial_item not in last_bot)`.
   - Returns `final_active_item`, `expected_shifted_item`, `state_shift_handled`, `goal_completed_on_shifted_item`, and `transcript`.

### 4.4 Demo Entry Point (`synthetic_sim_demo.py`)

- `run_demo() -> dict[str, object]` runs a 12-prompt return batch across 4 products, 3 reasons, and 3 personas, prunes clusters with `max_per_cluster=2` (down to 4 prompts), adds 2 adversarial probes, audits workload skew against a `50% return / 50% billing` target, and compares `run_user_simulation` on both `TargetReturnChatbot(update_state_on_shift=False)` and `TargetReturnChatbot(update_state_on_shift=True)` for an `A17 -> B12` shift on turn 2.

---

## 5. Gherkin Scenarios

```gherkin
Feature: Single-Turn Synthetic Diversity, Workload Audit, and Multi-Turn User Simulation

  Scenario: Generating diverse single-turn prompts across personas and pruning topic clusters
    Given product seeds, valid return reasons, and 3 distinct personas
    When SingleTurnSimulator expands prompts and TopicClusterPruner caps max_per_cluster=2
    Then repeated template clusters are trimmed while all persona groups remain represented

  Scenario: Auditing synthetic datasets for unrealistic cases and workload distribution skew
    Given a synthetic batch with 90% refund queries vs target production distribution of 50% refund / 50% billing
    When SyntheticAuditor validates representation and workload skew
    Then workload_distribution_valid is False warning against reporting unadjusted absolute system-level metrics

  Scenario: Running multi-turn SimulatedUserAgent verifying mid-conversation state shift (A17 -> B12)
    Given a SimulatedUserAgent with "impatient_customer" persona, return goal, and shift on turn 2 from "A17" to "B12"
    When conversing with a context-tracking TargetReturnChatbot
    Then active return item transitions cleanly from "A17" to "B12" and goal completes

  Scenario: Catching sticky-state chatbot failures when conversational shift is ignored
    Given a buggy chatbot that locks onto the first mentioned item ID and ignores turn 2 parameter changes
    When run_user_simulation evaluates the transcript
    Then state_shift_handled is False pinning the exact failure on shift turn 2

  Scenario: Producing cold-start and adversarial safety test prompts without live PII
    Given an unlaunched system with zero live logs requiring adversarial jailbreak + policy probes
    When generating synthetic adversarial seeds
    Then realistic edge probes are emitted containing zero email/PII artifacts
```
