# Performing Inference with Memories: System Instructions, History & Procedural Adaptation

## Purpose of This Document

Even when you extract and retrieve the right memories, *where* you place them inside an LLM's context window governs accuracy, multimodal support, and prompt focus. This guide explains the **Hybrid placement strategy**—comparing **System Instructions** against **Conversation History / Tool Output**—walks through the practical hazards of **over-influence**, **dialogue confusion**, **multimodal restrictions**, and **system-prompt locking**, and contrasts **online procedural memory** against slow offline **fine-tuning (RLHF)**.

## What This Document Covers

1. **Hybrid Memory Placement (`System Instructions` vs. `History / Tool Output`):** Which memories belong in `<MEMORIES>` system blocks versus dialogue `contents`.
2. **Tradeoffs, Constraints & Failure Guardrails:** Solving over-influence, text-only enforcement, perspective consistency, dialogue framing, and reactive tool locking.
3. **Procedural Memory vs. Fine-Tuning (RLHF):** Adapting agent behavior immediately on the next turn without retraining model weights.
4. **Architecture & End-to-End Walkthrough:** Tracing [`inference_placement.py`](inference_placement.py), [`inference_placement_demo.py`](inference_placement_demo.py), [`specs/inference-memory-placement.md`](specs/inference-memory-placement.md), and [`tests/test_inference_placement.py`](tests/test_inference_placement.py).
5. **Local Verification:** Running the offline `unittest` suite and placement demo.
6. **Applying These Principles From Scratch:** Designing safe context assemblers in any new LLM project.

---

## 1. The Hybrid Placement Strategy *(Recommended)*

A single placement slot rarely fits every type of memory cleanly. Combine two zones deliberately:

- **System Instructions (`<MEMORIES>` block):** Reserve for **stable, global text memories** (such as user profile attributes and standing playbooks) needed across turns, rendered dynamically via templates:
  ```jinja
  {{ system_instructions }}
  <MEMORIES>
  Here is some information about the user:
  {% for retrieved_memory in data %}* {{ retrieved_memory.memory.fact }} {% endfor %}
  </MEMORIES>
  ```
- **Conversation History / Tool Output:** Place **transient, episodic, or multimodal memories** right before dialogue history (`before_history`), directly before the latest user message (`before_latest_turn`), or inside reactive `load_memory(query, tool_context)` tool responses.

---

## 2. Tradeoffs, Constraints & Guardrails

| Dimension | System Instructions | Conversation History / Tool Output |
| :--- | :--- | :--- |
| **Authority & separation** | High instruction authority; keeps the chat log clean | Interleaved into turn history (higher noise and token footprint) |
| **Primary risk** | **Over-influence** on unrelated tasks (e.g., bringing marathon hobbies into a SQL `JOIN` fix) | **Dialogue confusion** (model assumes injected text was spoken by the user) |
| **Technical constraints** | Requires dynamic templates; **text-only** (no inline images/audio); **incompatible with reactive memory-as-a-tool** once system prompt is locked | Must frame context as background reference, keep user memories **first-person**, and carries multimodal parts + `load_memory` tool outputs |

Four simple runtime checks prevent these hazards deterministically:
1. Reject any memory with `media_part` targeted at `system_instruction` (`ValueError`).
2. Suppress unrelated optional (`not always_include`) stable memories when `suppress_unrelated_overinfluence=True` finds zero overlap with the active prompt.
3. Wrap history injections in an explicit non-spoken frame (`[MEMORY CONTEXT — background reference, not spoken dialogue]`) and warn if perspective is not `first_person`.
4. Append reactive `load_memory` results strictly into `prompt.contents` after `system_locked=True`.

---

## 3. Procedural Memory vs. Fine-Tuning (RLHF)

| Dimension | Procedural Memory | Fine-Tuning / RLHF |
| :--- | :--- | :--- |
| **Adaptation speed** | **Fast, online** (takes effect immediately on the next turn) | **Slow, offline** dataset curation & training cycle |
| **Mechanism** | Injects proven playbooks or schema rules directly into the prompt (**in-context learning**) | Modifies underlying neural network model weights |
| **Infrastructure** | Memory Manager + prompt assembly only | Labeled training sets, GPU clusters, model rollouts |

When an agent misses a formatting requirement *(such as failing to return valid JSON)*, storing a procedural playbook (`"Always format service health responses as valid JSON."`) fixes the very next response without touching `model_weights_version`.

---

## 4. Architecture & End-to-End Walkthrough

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

Walk through the lesson's code and verification files:

1. **Specification ([`specs/inference-memory-placement.md`](specs/inference-memory-placement.md)):** Defines SDD rationale, hybrid Mermaid diagram, component constraints, and five Gherkin acceptance scenarios.
2. **Core Implementation ([`inference_placement.py`](inference_placement.py)):**
   - `MemoryEntry` captures `fact`, `stability` (`stable` / `transient` / `procedural`), `perspective` (`first_person` / `third_person`), optional `media_part`, and `always_include`.
   - `render_system_memories_block()` renders `<MEMORIES>...</MEMORIES>`, raises `ValueError` on `media_part`, and drops irrelevant memories when `suppress_unrelated_overinfluence=True`.
   - `inject_memories_into_history()` prepends the non-spoken framing banner and emits warnings when `perspective != "first_person"`.
   - `LoadMemoryTool` verifies `prompt.system_locked=True` and appends tool `function_response` + media into `prompt.contents`.
   - `HybridContextAssembler` splits memories automatically across system instructions and history, and `ProceduralAdaptableAgent` proves online playbook adaptation while keeping `model_weights_version == "base-weights-v1.0"`.
3. **Runnable Demo ([`inference_placement_demo.py`](inference_placement_demo.py)):** Exercises the text-only system guard against `gs://bucket/logo.png`, suppresses marathon hobbies during a Python stack trace query, triggers post-lock `LoadMemoryTool`, and adapts `ProceduralAdaptableAgent` from plain text (`false`) to JSON (`true`) without weight changes.
4. **Automated Tests ([`tests/test_inference_placement.py`](tests/test_inference_placement.py)):** `InferencePlacementTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python inference_placement_demo.py
```

Expected verification behavior:
- All 6 tests in `InferencePlacementTests` pass (`OK`).
- `inference_placement_demo.py` outputs JSON confirming:
  - `multimodal_blocked_in_system: true`
  - `system_instruction_has_python: true` and `marathon_suppressed_overinfluence: true`
  - `before_procedural_json: false`, `after_procedural_json: true`, and `weights_unchanged: true`.

---

## 6. Applying These Principles From Scratch in Any New Project

To assemble context windows cleanly in any new agent framework or custom runner:

1. **Use Hybrid Routing Explicitly:** Keep durable text rules and core profile traits in `system_instruction`, and route episodic notes, reactive tool outputs, and all `media_part` memories into conversation `contents`.
2. **Enforce Text-Only System Validation at Assembly Time:** Raise a clear error if multimodal memories target `system_instruction` rather than waiting for an opaque LLM API failure.
3. **Suppress Unrelated Stable Injections:** Filter or gate optional profile facts on topic relevance so hobbies or tangential context never bias technical queries.
4. **Frame History Injections Clearly & Consistently:** Wrap injected turns in non-spoken framing labels and standardize user memories to first-person wording.
5. **Prefer Procedural Playbooks Before Fine-Tuning:** When fixing formatting, routing, or tool-selection mistakes, inject proven procedural rules online first and reserve RLHF/fine-tuning for true capability gaps.
