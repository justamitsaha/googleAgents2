# Design Sessions for Multi-Agent Systems

## Purpose of This Document

Once a system grows from a single agent into a team of specialists, you have to decide who sees what: should every agent share one central transcript of every tool call and thought, or should specialists operate as isolated black boxes that only exchange clean inputs and final answers?

**The purpose of this document** is to clarify the difference between **unabridged session history** and **single-turn LLM context**, compare ADK's two multi-agent session architectures—**Shared Unified History** (`sub_agents`, `output_key`) versus **Separate Individual Histories** (`Agent-as-a-Tool`, **A2A**)—and show how both patterns are modeled and verified offline in this folder.

### What This Document Covers
1. **Session History vs. LLM Context**: Why the stored transcript stays complete even when an agent reads only a filtered, speaker-labeled slice.
2. **Approach 1: Shared Unified History (`sub_agents` + `output_key`)**: Central chronological event logs and shared state handoffs.
3. **Approach 2: Separate Individual Histories (`Agent-as-a-Tool` & A2A)**: Black-box specialist sessions that hide intermediate reasoning and tool calls.
4. **Pattern Comparison & Selection Guide**: Choosing the right topology for tightly coupled vs. decoupled teams.
5. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`multi_agent_sessions.py`](multi_agent_sessions.py), [`multi_agent_session_demo.py`](multi_agent_session_demo.py), and [`tests/test_multi_agent_sessions.py`](tests/test_multi_agent_sessions.py).
6. **Local Verification**: Running the offline test suite and side-by-side comparison demo.
7. **Applying These Principles From Scratch in Any New Project**: A practical checklist for designing clean multi-agent session boundaries.

---

## 1. Session History vs. LLM Context

- **Session history:** The permanent, unabridged chronological transcript of every user message, agent response, tool call, and observation across the conversation.
- **LLM context:** The tailored payload sent to the LLM for a single turn—built from relevant excerpts of history plus formatting, speaker labels, or guiding preambles.

Session architecture decides **what history is shared across agents**, independent of how each individual agent filters or formats its own prompt context.

---

## 2. Two Multi-Agent Session Architectures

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

### Approach 1: Shared Unified History
- **Model:** Every participating agent reads from and appends its messages, tool calls, and observations to **one central root session** in chronological order.
- **Context processing:** Before calling an LLM, a sub-agent can filter the shared log by author or prepend speaker labels (`[researcher]`) without mutating the underlying session history.
- **ADK delegation (`LlmAgent`):** Passing `sub_agents=[...]` executes delegation inside the **root session**, and setting `output_key="..."` saves each sub-agent's final output into shared session `state` for downstream siblings. *(Keep `output_key` names unique across siblings so they never overwrite one another.)*

```python
from google.adk.agents import LlmAgent

sub_agent_1 = LlmAgent(...)
sub_agent_2 = LlmAgent(..., output_key="draft_summary")
root_agent = LlmAgent(..., sub_agents=[sub_agent_1, sub_agent_2])
```

### Approach 2: Separate Individual Histories
- **Model:** Each agent maintains its own **private session history** and behaves as an isolated "black box" to callers and peers.
- **Visibility boundary:** Internal thoughts, intermediate reasoning steps, and internal tool calls stay strictly inside the specialist's private log.
- **Communication:** Agents exchange only explicit inputs and final, self-contained outputs via two standard patterns:
  - **Agent-as-a-Tool:** The parent agent calls a specialist agent just like a Python tool function, receiving only the final return value.
  - **Agent-to-Agent (A2A) Protocol:** Autonomous agents exchange structured peer messages (`A2AMessage` → `A2AResponse`) while keeping internal sessions private.

### Choosing Between Them

| Dimension | Shared Unified History | Separate Individual Histories |
|---|---|---|
| **Log topology** | Single central chronological session | One private session per agent |
| **Intermediate steps** | Visible to collaborators (filterable/labelable) | Hidden inside a private black-box log |
| **Best fit** | Tightly coupled multi-step handoffs (`sub_agents`, `output_key`) | Decoupled specialists (`Agent-as-a-Tool`, A2A) |

---

## 3. End-to-End Walkthrough of the Reference Implementation

This lesson folder contrasts both session architectures side-by-side in pure Python:

1. **Multi-Agent Session Engine ([`multi_agent_sessions.py`](multi_agent_sessions.py)):**
   - `build_llm_context()` filters `Session.events` by `authors` and prefixes `[author]` speaker labels without touching the unabridged session transcript.
   - `LlmAgent` validates unique `output_key`s across `sub_agents` (raising `ValueError` on duplicates) and implements `run_shared_delegation()`, writing intermediary tool calls/reasoning and `state[output_key]` into one shared root `Session`.
   - `AgentAsTool.invoke()` executes the specialist inside its own `private_session`, appending only `tool_call` and `tool_output` to `caller_session`.
   - `A2APeerEndpoint.handle_message()` records audit steps in `self.private_session` and returns only `A2AResponse`.
2. **Side-by-Side Demo ([`multi_agent_session_demo.py`](multi_agent_session_demo.py)):**
   - Runs `researcher` + `writer` inside one shared root session (`shared_session_event_count: 7`), projects a filtered `[writer]`/`[user]` LLM context (`filtered_context_count: 3`), and contrasts it against an orchestrator calling a black-box `AgentAsTool` (`researcher`) and `A2APeerEndpoint` (`auditor`) where internal `search_docs` / `query_internal_ledger` calls stay hidden in private sessions.
3. **1-to-1 Gherkin Verification ([`tests/test_multi_agent_sessions.py`](tests/test_multi_agent_sessions.py) & [`specs/multi-agent-sessions.md`](specs/multi-agent-sessions.md)):**
   - Validates unabridged history vs. filtered/labeled LLM context, shared `sub_agents` + `output_key` handoffs, private `AgentAsTool` and `A2APeerEndpoint` isolation, and duplicate `output_key` rejection.

---

## 4. Local Verification

From this lesson directory, run the offline unit tests and comparison demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the multi-agent session demo:** `python multi_agent_session_demo.py`

---

## 5. Applying These Principles From Scratch in Any New Project

When designing session architecture for a new multi-agent application from scratch:

1. **Keep session history unabridged and filter only the LLM context:** Never delete events from the stored session just to build a cleaner prompt—project filtered, speaker-labeled views per turn instead.
2. **Default to Shared Unified History for sequential pipelines:** Use `LlmAgent(sub_agents=[...])` with unique `output_key`s when step N+1 directly builds on step N's intermediate steps and shared `state`.
3. **Switch to Separate Histories (`Agent-as-a-Tool` or A2A) for autonomous specialists:** Encapsulate internal tool calls and reasoning inside private sessions whenever callers only care about clean, self-contained answers (or cross team/service boundaries).
4. **Guard `output_key` uniqueness & verify black-box boundaries offline:** Add startup checks preventing sibling `output_key` collisions and unit tests proving internal specialist tool calls never leak into orchestrator logs.
