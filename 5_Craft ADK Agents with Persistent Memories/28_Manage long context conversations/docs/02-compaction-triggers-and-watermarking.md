# Compaction Triggers, Watermarking & Persistence

## 1. Trigger Categories
- **Count-based triggers**: Fire compaction when accumulated turn count or token count exceeds a configured threshold (e.g., `compaction_interval=5`).
- **Time-based triggers**: Run background compaction after an inactivity gap (e.g., 15–30 minutes idle).
- **Event-based triggers**: Compact upon detecting that a sub-goal, task, or topic has concluded.

## 2. Execution & Tracking Rules
- **Run asynchronously in background**: Avoid blocking user responses during LLM summarization.
- **Persist summaries**: Reuse stored summaries across turns rather than re-summarizing repeatedly.
- **Track covered event boundaries**: Record which raw events are already compacted so they are omitted from future prompts alongside `overlap_size` verbatim tail turns.
