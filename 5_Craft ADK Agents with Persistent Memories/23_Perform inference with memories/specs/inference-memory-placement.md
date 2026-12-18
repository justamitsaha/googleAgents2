# Spec: Placing Retrieved Memories at Inference

## 1. Background ("Why")

Retrieving accurate memories still produces poor answers if they are placed in the wrong slot of the model's context window. Putting multimodal parts into text-only system instructions crashes requests; stuffing irrelevant hobbies into system prompts derails unrelated technical queries; and injecting third-person notes into dialogue without framing tricks the model into thinking the user spoke them.

The hybrid placement specification enforces four structural guardrails at inference time:
- **Hybrid routing (`HybridContextAssembler`):** Stable text profiles and procedural playbooks occupy `<MEMORIES>` inside `system_instruction`, while transient episodic notes and multimodal (`media_part`) memories route into conversation `contents`.
- **Text-only & over-influence guards:** `render_system_memories_block()` raises `ValueError` on `media_part` and suppresses unrelated memories (`suppress_unrelated_overinfluence=True`) when token overlap with the prompt is zero unless `always_include=True`.
- **History framing & post-lock reactive tools:** `inject_memories_into_history()` wraps notes in `[MEMORY CONTEXT — background reference, not spoken dialogue]` and warns on non-`first_person` perspective; `LoadMemoryTool` appends strictly to `prompt.contents` after `system_locked=True`.
- **Online procedural adaptation:** Injecting proven playbooks into prompts changes next-turn output behavior immediately without offline fine-tuning or changing `model_weights_version`.

## 2. Visual Architecture

```mermaid
flowchart TB
    Mems[Retrieved Memories] --> Split{Memory Classification}
    Split -->|Stable Global Profile| Sys[System Instructions\n<MEMORIES> Block — Text Only]
    Split -->|Procedural Playbook| Proc[System Instructions\nOnline Playbook Injection]
    Split -->|Transient / Episodic| Hist{Timing Mode}
    Split -->|Has Media Part| Hist
    Hist -->|Proactive| PreTurn[Inject Before History or Latest Turn\nFirst-Person + Non-Spoken Frame]
    Hist -->|Reactive| ToolRes[load_memory Tool Output in History\nPost-System-Lock]
    Sys & Proc & PreTurn & ToolRes --> LLM[LLM Context Window]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `re`, `json`, `unittest`)
- **System Template Pattern:** `<MEMORIES>\nHere is some information about the user:\n...\n</MEMORIES>`
- **History Positions Supported:** `"before_history"` and `"before_latest_turn"`

## 4. Technical Design

| Component | Role | Contract / Constraints |
| :--- | :--- | :--- |
| `MemoryEntry` | Inference-ready memory item | Carries `fact`, `stability` (`stable` \| `transient` \| `procedural`), `perspective` (`first_person` \| `third_person`), optional `media_part`, `always_include` |
| `render_system_memories_block()` | System instruction renderer | Rejects `media_part` with `ValueError`; filters zero-overlap entries when `suppress_unrelated_overinfluence=True` and `not always_include` |
| `inject_memories_into_history()` | Dialogue context injector | Validates position (`before_history` \| `before_latest_turn`); prepends non-spoken banner and emits perspective warning when `perspective != "first_person"` |
| `LoadMemoryTool` | Post-lock reactive retriever | Requires `prompt.system_locked=True`; appends `function_response` + media parts solely to `prompt.contents` |
| `HybridContextAssembler` | Hybrid context orchestrator | Routes `media_part` / `transient` to history and remaining text memories to system instructions; returns locked `InferencePrompt` |
| `ProceduralAdaptableAgent` | Online vs. RLHF demonstrator | Updates behavior next turn via `learn_playbook()` while preserving `model_weights_version = "base-weights-v1.0"` |

**Placement Invariants:**
1. System instructions never receive `media_part` payloads (`ValueError`).
2. Reactive `LoadMemoryTool` calls never mutate `prompt.system_instruction`.
3. `ProceduralAdaptableAgent` flips JSON schema compliance via prompt playbook injection without changing model weights.

## 5. Gherkin Scenarios

```gherkin
Feature: Inference Memory Placement, Constraints, and Online Procedural Adaptation

  Scenario: Rendering system instructions via template and rejecting multimodal parts
    Given stable text user memories
    When rendered into system instructions with <MEMORIES> framing
    Then system_instruction contains every bullet fact cleanly separated from dialogue
    When a memory containing inline image bytes targets system_instruction
    Then a ValueError is raised enforcing text-only system instructions

  Scenario: Guarding system instruction over-influence on unrelated queries
    Given a user profile memory "User loves marathon running" and an unrelated SQL query "Fix JOIN syntax"
    When over-influence protection flags or filters irrelevant stable injections on low overlap
    Then the prompt stays focused on SQL without dragging marathon running into the answer

  Scenario: Injecting transient memories into conversation history with perspective consistency
    Given an episodic preference with third-person phrasing vs first-person phrasing
    When injected immediately before the latest user message in conversation history
    Then non-first-person wording emits a perspective warning
    And non-spoken context framing prevents treating the memory as spoken user dialogue

  Scenario: Executing Hybrid placement alongside reactive load_memory tool incompatibility proof
    Given stable profile facts, transient multimodal image memory, and reactive load_memory
    When HybridContextAssembler prepares turn 1 and load_memory fires mid-turn
    Then stable text occupies system_instruction while transient media enters conversation contents
    And reactive load_memory output appends strictly to conversation history after system_instruction is locked

  Scenario: Adapting agent behavior online via procedural memory without fine-tuning
    Given an initial turn failing JSON schema formatting without model weight updates
    When a procedural playbook memory recording the exact schema rule is added
    Then the very next turn injects the playbook inline and produces compliant output with weights_version unchanged
```
