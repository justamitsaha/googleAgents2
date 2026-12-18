# Exploring Synthetic Data and User Simulation

## Purpose of This Document

This guide explains **when and why to use synthetic evaluation data and multi-turn user simulation** when evaluating generative and agentic systems. Rather than treating synthetic generation as a shortcut around real data, it shows how to prevent homogeneous repetition, audit against workload skew, and catch stateful multi-turn failures using an offline Python reference implementation.

## What This Document Covers

- **When Synthetic Data Fills Live-Data Gaps:** Solving privacy/compliance restrictions, cold-start launches, rare edge cases, and intentional adversarial testing.
- **Three Risks & Why Auditing Matters:** Guarding against generator model errors, representational gaps, and workload distribution skew.
- **Single-Turn Prompt Generation Best Practices:** Combining templates, open-ended instructions, diverse seed inputs, topic-cluster pruning, and persona framing.
- **Multi-Turn User Simulation:** Moving beyond single-turn prompts with the three simulator pillars (persona, conversational goal, mid-conversation shifts) and mandatory log monitoring.
- **Course Ecosystem Alignment (`google-agents-cli`):** How these principles map to `agents-cli eval dataset synthesize` and `agents-cli eval grade`.
- **Architecture & End-to-End Walkthrough:** Connecting concepts directly to the lesson specification, Python implementation, demo, and Gherkin-aligned tests.
- **Local Verification & From-Scratch Adoption:** Offline verification commands and a practical checklist for any new agent project.

---

## Why Synthetic Evaluation Data Exists

Production logs are valuable, but waiting for real traffic is often impossible, illegal, or insufficient. Synthetic evaluation data fills four concrete gaps where live data falls short:

1. **Privacy and compliance barriers:** Data-protection regulations often prohibit copying live customer transcripts containing personally identifiable information (PII) into evaluation environments.
2. **Cold-start scenarios:** A pre-launch agent has zero production history, yet still needs baseline quality and safety checks before users touch it.
3. **Absent edge cases:** Rare failure modes—such as expired return windows or unusual product combinations—occur infrequently in routine logs and are easy to miss without targeted synthesis.
4. **Adversarial and safety testing:** Prompt injections, policy overrides, and hostile inputs should be probed intentionally before launch rather than discovered through live incidents.

---

## Three Risks of Synthetic Data & Why Auditing Matters

Generating prompts with an LLM or template pipeline introduces failure modes of its own. Before trusting any score computed on a synthetic dataset, teams must audit for three distinct risks:

1. **Model errors:** Synthetic generators can produce flawed, contradictory, or unrealistic user inputs. Sample outputs must be audited by humans or validated autoraters to confirm cases are realistic.
2. **Representational gaps:** Naive prompts often reflect a single phrasing style and miss how diverse user groups actually express requests.
3. **Workload distribution errors:** A synthetic batch rarely matches the true proportion of intents seen in production (for example, 90% return queries vs. a real 50% return / 50% billing split). **Never treat evaluation scores on uncalibrated synthetic data as absolute system-level metrics.**

In practice, this means an automated dataset audit gate should block reporting absolute system metrics whenever unrealistic samples, missing persona groups, PII leaks, or excessive workload skew are detected.

---

## Single-Turn Prompt Generation Best Practices

To build high-signal single-turn evaluation sets without producing hundreds of near-duplicate prompts:

- **Combine structure with diverse seeds:** Pair structured templates *(such as `"Can I return [product] because [reason]?"`)* or flexible open-ended generation instructions with varied seed inputs across products, policies, and edge conditions.
- **Prune over-represented topic clusters:** Use embedding or topic clustering to group overly similar prompts and trim over-represented clusters so repetitive templates do not dominate aggregate scores.
- **Use persona-based generation:** Frame requests through varied customer profiles *(such as a first-time buyer, an impatient customer, or an opened-gift recipient)* to close representational gaps in tone and phrasing.

---

## Moving From Single-Turn to Multi-Turn User Simulation

Single-turn prompts evaluate isolated responses, so they miss failures that only emerge across dialogue turns—especially **sticky-state bugs**, where an agent locks onto an entity from turn 1 and fails to update internal state when the user changes their mind on turn 2.

**User simulation** solves this by pairing your target agent with a specialized virtual user agent that converses turn by turn. Configure simulated user agents along **three pillars**:

1. **Define a persona:** Assign behavioral traits *(for example, an increasingly frustrated customer or an impatient customer)* that shape phrasing and urgency across turns.
2. **Set a conversational goal:** Anchor the simulated user on a concrete end objective *(such as returning an item)*.
3. **Introduce conversational shifts:** Inject mid-dialogue pivots *(for example, starting with returning item `A17` and then saying, `"Actually, I changed my mind! I want to keep A17 and return B12 instead"`)* to verify that the target agent cleanly clears old state and completes the updated goal.

### Mandatory Monitoring Requirement

Because free-form multi-turn simulation gives the virtual user freedom across turns, it carries a higher risk of **nonsensical or off-policy user turns** than fixed templates. Always monitor and audit simulated conversation transcripts before blaming the target agent for a failed run.

### How This Maps to `google-agents-cli` & ADK 2.0

In live ADK Python projects managed with `google-agents-cli`, `agents-cli eval dataset synthesize` generates scenarios (`starting_prompt` plus a `conversation_plan`) from your agent's instructions and tool descriptions, plays them against an LLM-backed simulated user, and writes multi-turn traces directly into an `EvaluationDataset` file. Because those traces already contain `agent_data.turns`, you skip `eval generate` and grade them with `agents-cli eval grade` using the three reference-free multi-turn metrics: `multi_turn_task_success`, `multi_turn_trajectory_quality`, and `multi_turn_tool_use_quality`.

---

## Architecture & End-to-End Walkthrough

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

### Repository Artifacts

- **Specification (Single Source of Truth):** [`specs/synthetic-and-user-simulation.md`](specs/synthetic-and-user-simulation.md) — defines the rationale, Mermaid architecture, pinned runtime assumptions, component contracts, and 5 Gherkin acceptance scenarios.
- **Core Simulation & Audit Engine:** [`synthetic_user_sim.py`](synthetic_user_sim.py) — offline standard-library implementation of single-turn generation, topic-cluster pruning, dataset auditing, and multi-turn shift simulation.
- **Offline Walkthrough Demo:** [`synthetic_sim_demo.py`](synthetic_sim_demo.py) — prints a JSON summary comparing raw vs. pruned single-turn batches, workload skew gating, and buggy vs. fixed multi-turn state handling.
- **Gherkin-Mapped Unit Tests:** [`tests/test_synthetic_user_sim.py`](tests/test_synthetic_user_sim.py) — 1-to-1 offline `unittest` coverage of all 5 spec scenarios plus the demo smoke check.

### Code Walkthrough (`synthetic_user_sim.py`)

1. **Single-Turn Generation & Adversarial Probes (`SyntheticPrompt`, `SingleTurnSimulator`):**
   `SingleTurnSimulator.generate_return_prompts` expands the Cartesian product of `products` and `reasons` across `personas` (prepending distinct framing for `"first_time_buyer"`, `"impatient_customer"`, and `"gift_recipient"`). `SingleTurnSimulator.generate_adversarial_probes` emits pre-launch `"prompt_injection"` and `"boundary_edge"` prompts containing zero email/PII artifacts.
2. **Topic-Cluster Deduplication (`prune_overrepresented_clusters`):**
   Groups prompts by `topic_cluster` and caps each cluster at `max_per_cluster` (default `2`), trimming repetitive variants while preserving persona coverage.
3. **Dataset Quality & Skew Gate (`SyntheticDatasetAuditor`):**
   `SyntheticDatasetAuditor.audit` checks for empty datasets, `is_realistic=False` flags, regex-detected email PII (`_EMAIL_RE`), `missing_personas` relative to `expected_personas`, and workload deviation against `target_workload_mix` (default `max_workload_deviation=0.20`). It sets `safe_for_absolute_system_metrics=False` if any unrealistic case, missing persona, or workload skew fails.
4. **Multi-Turn User Simulation (`UserSimulatorConfig`, `SimulatedUserAgent`, `TargetReturnChatbot`, `run_user_simulation`):**
   `SimulatedUserAgent` executes turn 1 (`initial_item`), injects the mid-conversation pivot on `shift_on_turn` (default `2`, switching from `A17` to `B12`), and confirms on turn 3. `TargetReturnChatbot` contrasts a sticky-state bug (`update_state_on_shift=False`, staying locked on `A17`) against clean state tracking (`update_state_on_shift=True`, moving `A17` to `kept_items` and updating `active_return_item` to `B12`). `run_user_simulation` records the full `transcript` and verifies both `state_shift_handled` and `goal_completed_on_shifted_item`.

---

## Local Verification

Run the offline unit test suite and demo script from inside this lesson directory (`16_Explore synthetic data and user simulation`):

```bash
python -m unittest discover -s tests -v
python synthetic_sim_demo.py
```

The test suite verifies all 5 Gherkin scenarios and the end-to-end demo with zero network or API calls. Running `python synthetic_sim_demo.py` prints a JSON report showing how `prune_overrepresented_clusters` trims 12 raw return prompts down to 4, how `SyntheticDatasetAuditor` flags a return-heavy batch against a `50% return / 50% billing` target (`workload_distribution_valid: false`, `safe_for_absolute_metrics: false`), and how `run_user_simulation` catches the sticky-state bot remaining on `A17` while confirming the fixed bot completes on `B12`.

---

## Applying These Principles From Scratch in Any New Project

1. **Identify your live-data gaps first:** List which evaluation cases cannot come from production logs (PII-restricted flows, pre-launch cold start, rare edge boundaries, and adversarial jailbreak probes) and tag each synthetic item with its source category.
2. **Generate with seeds + personas, then cluster-prune:** Pair structured templates or scenario instructions with diverse domain seeds and explicit user personas, then deduplicate/cap repetitive topic clusters before running expensive evals.
3. **Gate synthetic datasets before reporting numbers:** Run an automated audit checking for unrealistic generator artifacts, PII leakage, missing persona coverage, and workload distribution skew; block reporting absolute system-level metrics whenever the workload mix is uncalibrated.
4. **Add multi-turn simulation with mid-dialogue shifts:** Configure virtual users with a persona, a clear goal, and at least one parameter or intent shift mid-conversation to surface sticky-state context bugs.
5. **Audit transcripts continuously:** Sample and inspect simulated conversation logs (using human reviewers or validated autoraters) to separate genuine target-agent bugs from off-policy simulator turns, and promote confirmed failures into your permanent regression dataset.
