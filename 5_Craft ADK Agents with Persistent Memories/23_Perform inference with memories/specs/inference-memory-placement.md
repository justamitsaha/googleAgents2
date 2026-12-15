# Spec: Placing Retrieved Memories at Inference

## Architecture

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

## Scenarios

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
