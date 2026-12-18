# Define Context Engineering

## Purpose of This Document

Because language models are stateless, every single API call starts fresh with whatever fits inside its context window. Beginners often try to solve memory by stuffing entire conversation logs, every available document, and all domain playbooks into one giant prompt—causing token bills to skyrocket and accuracy to drop as the model loses focus (**context rot**).

**The purpose of this document** is to define **context engineering**—explaining how it differs from static prompt engineering, the **three categories of context anatomy**, the **four-stage per-turn lifecycle** (blocking hot-path assembly vs. background memory consolidation), and how ADK's **Persistence Triad (`Session`, `Memory`, `Skills`)** maps to managed Gemini platform services, all demonstrated offline in this folder.

### What This Document Covers
1. **Prompt vs. Context Engineering & Why Not Include Everything**: Fighting cost bloat and context rot through compression and pruning.
2. **Three Categories of Context Anatomy**: Behavioral guidance, substantive evidence, and immediate task grounding.
3. **The 4-Stage Per-Turn Lifecycle & ADK Persistence Triad**: Retrieve → Assemble (hot-path) → Execute → Consolidate (background), mapped to Sessions, Memory Bank, and Skills Registry.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`context_engine.py`](context_engine.py), [`context_lifecycle_demo.py`](context_lifecycle_demo.py), and [`tests/test_context_engineering.py`](tests/test_context_engineering.py).
5. **Local Verification**: Running the offline test suite and context-lifecycle demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for designing lean, persistent context pipelines.

---

## 1. Prompt Engineering vs. Context Engineering

- **LLMs are stateless:** An LLM has no built-in recall between calls; it sees *only* the payload passed into the current request.
- **Prompt engineering** crafts static system instructions (persona, formatting rules, tone).
- **Context engineering** dynamically assembles a **state-aware payload on every turn**—combining instructions, compressed history, retrieved memories, RAG facts, and on-demand skills—so the model receives **no more and no less** than what it needs right now.

### Why You Cannot Just Include Everything
1. **Cost & latency:** Massive input payloads slow time-to-first-token and multiply token spend on every turn.
2. **Context rot:** As prompts grow bloated with stale turns and irrelevant facts, model attention degrades and key constraints get missed.
3. **Mitigation:** Dynamically **compress older history** into compact summaries while **pruning** irrelevant memories and skills before the model call runs.

---

## 2. Three Categories of Context Anatomy

Organizing every turn payload into three distinct buckets makes token budgeting and debugging straightforward:

1. **Behavioral Guidance** *(dictates how to reason and act)*: System instructions, tool schemas, and few-shot examples.
2. **Substantive Evidence** *(facts and procedures to reason over)*: Long-term memories, RAG/external knowledge documents, loaded domain skills, tool outputs, sub-agent outputs, and artifacts.
3. **Immediate Task** *(grounds the current turn)*: Compressed conversation history summary + recent verbatim turns, temporary session scratchpad state, and the current user prompt.

---

## 3. The 4-Stage Lifecycle & ADK Persistence Triad

```mermaid
flowchart LR
    Q["User Prompt"] --> R["1. Retrieve (Memory Bank, RAG, Session, Skills Registry)"]
    R --> A["2. Assemble (Hot Path: 3 Categories + History Compression + Pruning)"]
    A --> E["3. Execute (Iterative LLM + Tool Loop)"]
    E --> RESP["Return Response to User"]
    E -.->|"Background async"| P["4. Consolidate & Persist (Memory Bank + Session)"]
```

### Four Stages on Every Turn
1. **Retrieve:** Pull relevant long-term memories, RAG passages, on-demand skills, and recent session events using the user's query and metadata.
2. **Assemble *(blocking hot-path)*:** Compress history within your token budget, prune unrelated items, and construct the 3-category payload *before* the LLM call proceeds.
3. **Execute:** Run the iterative LLM + tool loop until a final response is produced.
4. **Update / Consolidate *(background)*:** Persist new turn insights into long-term memory asynchronously *after* execution so consolidation never slows down the user's response.

### ADK Persistence Triad ↔ Gemini Platform

| ADK Component | Conceptual Role | Gemini Platform Managed Service |
|---|---|---|
| **Session** | Temporary scratchpad for turn-by-turn state of **one** conversation | **Sessions on Gemini platform** |
| **Memory** | Long-term filing cabinet consolidating facts **across** sessions | **Memory Bank on Gemini platform** |
| **Skills** | On-demand, evolving domain expertise loaded only when relevant | **Skills Registry on Gemini platform** |

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models all three anatomy buckets, anti-rot compression, and the ADK Persistence Triad in pure Python:

1. **Context Engine ([`context_engine.py`](context_engine.py)):**
   - Defines typed dataclasses for `BehaviorContext`, `EvidenceContext`, `ImmediateContext`, and `ContextPayload`.
   - `compress_history()` summarizes older turns into `"Earlier summary: ..."` once total turn tokens exceed `history_budget_tokens`, while keeping recent turns intact within budget (`was_compressed=True`).
   - `SessionStore` isolates turns and scratchpad keys per `session_id`; `MemoryBank` consolidates cross-session user facts and retrieves only query-overlapping entries; `SkillsRegistry` loads only keyword-relevant skills.
   - `ContextManager.run_turn()` runs `retrieve()` and `assemble()` synchronously on the hot path before `llm_fn(payload)`, then updates the session and records background consolidation jobs.
2. **Context Lifecycle Demo ([`context_lifecycle_demo.py`](context_lifecycle_demo.py)):**
   - Seeds 6 verbose turns in `sess-1` to trigger history compression, loads only the `"billing-dispute-playbook"` skill (pruning `"warehouse-safety"`), discovers a user preference (*"prefer concise CSV tables"*), and proves that a brand-new `sess-2` has zero `sess-1` turns yet automatically recalls the consolidated preference from `MemoryBank`.
3. **1-to-1 Gherkin Verification ([`tests/test_context_engineering.py`](tests/test_context_engineering.py) & [`specs/context-engineering.md`](specs/context-engineering.md)):**
   - Verifies 3-category payload assembly, token-budget history compression, pruning of unrelated memories/skills, hot-path assembly before LLM + background persistence after, and `SessionStore` vs. `MemoryBank` separation.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and context-lifecycle demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the context lifecycle demo:** `python context_lifecycle_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When engineering context for any new AI agent from scratch:

1. **Separate your prompt payload into Behavior, Evidence, and Immediate Task:** Keep static behavioral rules cleanly isolated from per-turn evidence and conversation turns so you can budget tokens per section.
2. **Set an explicit `history_budget_tokens` ceiling:** Never pass unbounded chat logs—summarize older turns automatically once history crosses your threshold.
3. **Retrieve selectively across all evidence stores:** Query memories, RAG docs, and skills by relevance rather than injecting every stored fact or playbook into every turn.
4. **Move memory extraction off the hot path:** Assemble context synchronously before the LLM call, and run memory consolidation asynchronously in the background after replying.
5. **Respect the Session vs. Memory vs. Skills split:** Use Session for current-thread state, Memory Bank for cross-session user recall, and Skills for reusable domain procedures—and unit-test cross-session recall offline.
