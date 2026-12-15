# Compaction Strategies & ADK Context Controls

## 1. Why Unbounded Session Logs Fail at Scale
- **Context window limits**: Exceeding model token caps fails the API call.
- **API costs**: Token-based pricing scales with full history replayed per turn.
- **Latency**: Larger inputs increase model time-to-first-token and response latency.
- **Quality**: Irrelevant noise and autoregressive errors degrade reasoning.

## 2. Three Compaction / Trimming Strategies
- **Keep the last *N* turns** *(sliding window)*: Keeps the *N* most recent invocations and drops older ones from inference without modifying stored session history:
  ```python
  from google.adk.apps import App
  from google.adk.plugins.context_filter_plugin import ContextFilterPlugin

  app = App(
      name="hello_world_app",
      root_agent=agent,
      plugins=[ContextFilterPlugin(num_invocations_to_keep=10)],
  )
  ```
- **Token-based truncation**: Walks backward from the newest message accumulating token counts until reaching `max_tokens` (e.g., `4000`), truncating anything older.
- **Recursive summarization**: Periodically summarizes older history in the background via LLM, prepending the persisted summary before recent verbatim turns:
  ```python
  from google.adk.apps import App
  from google.adk.apps.app import EventsCompactionConfig

  app = App(
      name="hello_world_app",
      root_agent=agent,
      events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=1),
  )
  ```
