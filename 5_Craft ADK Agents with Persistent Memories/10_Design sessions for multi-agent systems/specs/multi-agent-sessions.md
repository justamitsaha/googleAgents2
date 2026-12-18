# Spec: Multi-Agent Session Architectures

## 1. Background
- **Purpose**: Distinguish **session history** (unabridged transcript) from **LLM context** (filtered/labeled turn payload), and compare ADK's two multi-agent session architectures: **Approach 1 (Shared Unified History)** via `LlmAgent(sub_agents=[...], output_key=...)` vs. **Approach 2 (Separate Individual Histories)** via `Agent-as-a-Tool` and **Agent-to-Agent (A2A)** black-box endpoints.
- **Why architecture choice matters**: Tightly coupled handoffs benefit from shared visibility and state keys, whereas decoupled specialists stay cleaner and more private when intermediate tool calls remain hidden inside private logs.

## 2. Visual Architecture

```mermaid
flowchart TB
    subgraph P1[1. Shared Unified History — ADK sub_agents]
        R1[root_agent: LlmAgent] --> S1[sub_agent_1\ntool_call + steps]
        R1 --> S2[sub_agent_2\noutput_key='summary']
        S1 -->|all intermediary events| US[(Shared Root Session\nEvents + State)]
        S2 -->|all events + state key| US
    end

    subgraph P2[2. Separate Individual Histories — Agent-as-Tool / A2A]
        R2[Orchestrator Agent] -->|Tool input or A2A Msg| B[Specialist Agent]
        B -->|internal steps only| PS[(Private Specialist Session)]
        B -->|final self-contained output only| R2
        R2 --> OS[(Orchestrator Session)]
    end
```

## 3. Pinned Versions
| Component / Pattern | Spec / API | Notes |
|---|---|---|
| Python | `>=3.11` | Typed runtime for multi-agent session simulation |
| Shared History API | `google.adk.agents.LlmAgent(sub_agents=[...], output_key=...)` | Appends intermediary events to root session; unique `output_key` per sibling |
| Black-Box Patterns | `AgentAsTool`, `A2APeerEndpoint` | Private specialist session per invocation; final output only crosses boundary |

## 4. Technical Design

### Multi-Agent Session Contracts (`multi_agent_sessions.py`)
1. **`Session`, `SessionEvent`, and `build_llm_context(...)`:**
   - `Session` keeps the unabridged chronological transcript (`events`) and shared `state`.
   - `build_llm_context()` projects filtered excerpts by `authors` with optional `[author]` speaker prefixes without mutating `session.events`.
2. **Approach 1 (`LlmAgent.run_shared_delegation`):**
   - Validates unique `output_key` across sibling `sub_agents` (raising `ValueError` on duplicates).
   - Appends every intermediary `tool_call`, `tool_output`, `reasoning`, and `agent_response` to the shared root session and writes `session.state[sub.output_key]`.
3. **Approach 2 (`AgentAsTool` & `A2APeerEndpoint`):**
   - `AgentAsTool.invoke()` isolates specialist steps inside `self.private_session`, logging only `tool_call` + `tool_output` in `caller_session`.
   - `A2APeerEndpoint.handle_message()` processes `A2AMessage` inside `self.private_session` and returns only `A2AResponse`.

## 5. Gherkin Scenarios

```gherkin
Feature: Multi-Agent Session History Architectures

  Scenario: Differentiating unabridged session history from filtered LLM context
    Given a shared session containing events from "user", "researcher", and "writer"
    When build_llm_context filters by author "researcher" with speaker labels enabled
    Then the unabridged session retains all events untouched
    And the constructed LLM context contains only labeled "researcher" and "user" excerpts

  Scenario: Shared unified history with ADK sub_agents and output_key
    Given root_agent = LlmAgent("coordinator", sub_agents=[researcher, writer]) where writer defines output_key="brief"
    When the coordinator delegates research then drafting in one root Session
    Then intermediary researcher tool calls, tool outputs, and writer drafts appear chronologically in the root Session
    And root Session state["brief"] stores writer's final output

  Scenario: Separate individual histories via Agent-as-a-Tool
    Given an orchestrator with a private specialist wrapped via AgentAsTool
    When the orchestrator invokes the specialist tool to analyze pricing
    Then the specialist's internal tool calls and reasoning are logged only in its private Session
    And the orchestrator's Session records only the tool call request and final output

  Scenario: Separate individual histories via A2A peer messaging
    Given an autonomous billing peer exposed as an A2APeerEndpoint with its own private Session
    When the orchestrator sends an A2A task message for invoice verification
    Then the peer writes intermediary audit steps to its own private Session
    And returns only a structured final A2AResponse without leaking private events

  Scenario: Detecting duplicate output_key configuration across sibling sub_agents
    Given two sub-agents configured on the same root LlmAgent with identical output_key="result"
    When initializing the root LlmAgent
    Then a ValueError is raised to prevent silent shared-state overwrites
```
