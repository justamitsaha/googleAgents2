# Gemini API `contents` Structure

## 1. Event-to-Content Mapping
- Stored session events map directly to Gemini's `contents` list, where each entry represents one turn/event:
  - **`role`**: Speaker identifier (`"user"` or `"model"`).
  - **`parts`**: List of structured payloads (`{"text": ...}`, images, function/tool calls, function/tool responses).

## 2. Multi-Turn Full-History Replay
- Because model endpoints and production workers are stateless, every turn must send the **entire accumulated `contents` list** in `client.models.generate_content(model="gemini-2.5-flash", contents=contents)`.
- Minimal two-turn payload shape:
  ```python
  contents = [
      {"role": "user", "parts": [{"text": "What is the capital of France?"}]},
      {"role": "model", "parts": [{"text": "The capital of France is Paris."}]},
  ]
  ```
- Flow per turn: Load session (`events` + `state`) -> append new user event -> convert events to `contents` -> invoke `generate_content` -> append tool/model events & mutate `state` -> persist session.
