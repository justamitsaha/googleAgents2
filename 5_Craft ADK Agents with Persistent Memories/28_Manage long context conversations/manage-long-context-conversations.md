# Managing Long-Context Conversations: Filtering, Truncation & Recursive Compaction

## Purpose of This Document

Multi-turn agents that blindly replay every raw message on every turn quickly run into token walls, ballooning API bills, slow time-to-first-token latency, and degraded reasoning from stale noise. This guide explains ADK's **non-destructive context management toolkit**—comparing **sliding-window trimming** (`ContextFilterPlugin`), **backward token-budget truncation**, and **background recursive summarization** (`EventsCompactionConfig`)—and shows how count, idle-time, and subgoal triggers work together with **watermark tracking** so no event is summarized twice.

## What This Document Covers

1. **Why Unbounded Session Logs Fail at Scale:** Token ceilings, cost scaling, latency, and reasoning noise.
2. **Three Compaction & Trimming Strategies:** Sliding window (`ContextFilterPlugin`), backward token budgeting, and recursive summarization (`EventsCompactionConfig`).
3. **Compaction Triggers, Background Execution & Watermarking:** Count, idle-time, and event triggers paired with persistent summaries and `covered_through_idx` watermarks.
4. **Architecture & End-to-End Walkthrough:** Tracing [`long_context_manager.py`](long_context_manager.py), [`long_context_demo.py`](long_context_demo.py), [`specs/long-context-compaction.md`](specs/long-context-compaction.md), and [`tests/test_long_context_manager.py`](tests/test_long_context_manager.py).
5. **Local Verification:** Running the offline `unittest` suite and long-context compaction demo.
6. **Applying These Principles From Scratch:** Bounding token growth cleanly without losing session history in any new project.

---

## 1. Why Unbounded Session Logs Fail at Scale

Sending an ever-growing transcript to the model on every turn breaks down along four dimensions:
- **Context window limits:** Overshooting model token limits crashes generation calls outright.
- **API costs:** Every turn pays input token pricing for the entire prior history all over again.
- **Latency:** Large prompt prefixes delay time-to-first-token and slow end-to-end replies.
- **Quality degradation:** Old dead ends, verbose tool logs, and autoregressive distractions pull attention away from the active goal.

---

## 2. Three Compaction & Trimming Strategies

ADK separates **stored session history** *(immutable audit record)* from the **active prompt payload** sent to the LLM using three complementary techniques:

| Strategy | How It Reduces Context | Destructive to Storage? | Best For |
| :--- | :--- | :--- | :--- |
| **Keep Last *N* Turns** *(Sliding Window)* | Sends only the most recent `N` invocations (`ContextFilterPlugin(num_invocations_to_keep=10)`). | **No** — full session events remain stored intact. | Short tactical chats where older turns aren't needed. |
| **Token-Based Truncation** | Walks backward from newest to oldest turn until adding another turn would exceed `max_tokens` (e.g., `4000`). | **No** — non-destructive read view. | Enforcing hard token ceilings across turns of wildly varying length. |
| **Recursive Summarization** | Summarizes compacted older turns asynchronously (`EventsCompactionConfig(compaction_interval=5, overlap_size=1)`), sending `summary + verbatim overlap tail`. | **No** — saves `PersistedCompactionSummary` alongside raw history. | Long sessions that still depend on early decisions and context. |

### Official ADK App Configuration Examples

**Sliding Window via `ContextFilterPlugin`:**
```python
from google.adk.apps import App
from google.adk.plugins.context_filter_plugin import ContextFilterPlugin

app = App(
    name="hello_world_app",
    root_agent=agent,
    plugins=[ContextFilterPlugin(num_invocations_to_keep=10)],
)
```

**Recursive Compaction via `EventsCompactionConfig`:**
```python
from google.adk.apps import App
from google.adk.apps.app import EventsCompactionConfig

app = App(
    name="hello_world_app",
    root_agent=agent,
    events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=1),
)
```

---

## 3. Triggers, Background Execution & Watermarking

Good compaction balances freshness with low summarization overhead through three trigger rules and three execution guarantees:

### Three Trigger Categories
- **Count-based triggers:** Fire compaction once accumulated uncompacted turns (or tokens) reach `compaction_interval` (e.g., `5`).
- **Time-based triggers:** Trigger background compaction after an inactivity gap (`idle_timeout_seconds`, such as 15–30 minutes idle) even when turn count hasn't hit the threshold yet.
- **Event-based triggers:** Compact immediately when a sub-goal, task, or topic concludes (`subgoal_completed=True`).

### Three Execution & Watermarking Rules
1. **Run asynchronously in the background:** Queue summarization off the hot response path so user turns never block waiting for a summarizer LLM call.
2. **Persist summaries across turns:** Store the generated `PersistedCompactionSummary` so future turns reuse it rather than re-summarizing old dialogue repeatedly.
3. **Track covered event watermarks (`covered_through_idx` + `overlap_size`):** Record the exact index up to which events are compacted (`len(events) - overlap_size`). Subsequent compactions fold only `prior_summary + newly_uncompacted_delta`, omitting already-covered raw turns from model prompts while preserving `overlap_size` recent turns verbatim.

---

## 4. Architecture & End-to-End Walkthrough

```mermaid
flowchart TB
    Raw[(Immutable Session Storage\nFull Events History)] --> Mode{Context Reduction Strategy}
    Mode -->|ContextFilterPlugin\nlast N turns| Slice[Read-Only Sliding Window]
    Mode -->|Token Truncator\nbackward budget| Tok[Newest Turns <= max_tokens]
    Mode -->|EventsCompactionConfig\nCount / Idle / Subgoal Trigger| BG[Async Background\nRecursive Summarizer]

    BG -->|prior summary + delta events| Sum[(Persisted Summary +\nWatermark Index + overlap_size)]
    Sum --> Render[Model Context = Summary +\nUncompacted Tail Turns]
    Slice & Tok & Render --> LLM[LLM Call]
```

Inspect each file in the lesson to trace the exact mechanics:

1. **Specification ([`specs/long-context-compaction.md`](specs/long-context-compaction.md)):** Captures SDD rationale, Mermaid context-reduction flow, pinned `EventsCompactionConfig` invariants, component contracts, and five Gherkin acceptance scenarios.
2. **Core Implementation ([`long_context_manager.py`](long_context_manager.py)):**
   - `ContextFilterPlugin(num_invocations_to_keep)` returns the newest `N` invocations (`>= 1`) while keeping `PersistedSession.events` untouched.
   - `TokenBudgetTruncator(max_tokens)` walks backward over reversed turns (`>= 1`) so assembled context never exceeds `max_tokens`.
   - `EventsCompactionConfig` enforces `compaction_interval >= 1` and `0 <= overlap_size < compaction_interval` (rejecting invalid configs with `ValueError`).
   - `App` evaluates `event_subgoal`, `count_interval`, and `time_idle` triggers, deduplicates pending `_BackgroundCompactionJob` entries per session, folds only `session.events[start_idx : new_covered_count]` inside `flush_background_compaction()`, and builds the prompt (`summary_block + uncompacted tail`) in `build_model_context()`.
3. **Runnable Demo ([`long_context_demo.py`](long_context_demo.py)):** Compares a 10-turn `ContextFilterPlugin(4)`, `TokenBudgetTruncator(max_tokens=45)`, and a 12-turn `EventsCompactionConfig(compaction_interval=5, overlap_size=1, idle_timeout_seconds=900.0)` session firing `count_interval` twice plus `time_idle` after a 20-minute gap—cutting context from `277` raw tokens down to `155` sent tokens.
4. **Automated Tests ([`tests/test_long_context_manager.py`](tests/test_long_context_manager.py)):** `LongContextManagerTests` (`unittest.TestCase`) maps 1-to-1 to all five Gherkin scenarios plus `test_demo_runs_cleanly`.

---

## 5. Local Verification

Run the offline unit test suite and demo script from inside this lesson folder:

```powershell
python -m unittest discover -s tests -v
python long_context_demo.py
```

Expected verification behavior:
- All 6 tests in `LongContextManagerTests` pass (`OK`).
- `long_context_demo.py` prints JSON confirming:
  - `filter_stored_events: 10` vs. `filter_tail_sent: 4` (non-destructive sliding window)
  - `token_truncated_tokens: 40` (`<= 45`)
  - `compaction_triggers_fired: ["count_interval", "count_interval", "time_idle"]`
  - `compaction_watermark_idx: 11`, `compaction_tail_kept_overlap: 1`, `compaction_raw_vs_sent_tokens: {"raw": 277, "sent": 155}`, and `recursive_summarizer_calls: 3`.

---

## 6. Applying These Principles From Scratch in Any New Project

To keep long conversations fast, affordable, and coherent in any new project:

1. **Keep Session Storage Immutable:** Treat trimming, token capping, and compaction as read/view optimizations over raw events—never delete raw transcripts when slicing model prompts.
2. **Start Simple with `ContextFilterPlugin` or Backward Token Caps:** Use last-*N* turn filtering for short stateful helpers, adding backward token budgeting whenever individual tool outputs vary wildly in size.
3. **Adopt `EventsCompactionConfig` with `overlap_size >= 1` for Deep Conversations:** Always preserve at least one recent verbatim turn (`overlap_size < compaction_interval`) so immediate pronoun/context references stay sharp right after compaction.
4. **Persist Both Summary Text and Watermark Index:** Store `covered_through_idx` beside the summary so background workers fold only uncompacted delta turns instead of re-reading covered history.
5. **Pair Count Triggers with Idle & Subgoal Triggers:** Add `idle_timeout_seconds` and explicit subgoal hooks so quiet or phase-based chats compact without waiting indefinitely for turn counts.
