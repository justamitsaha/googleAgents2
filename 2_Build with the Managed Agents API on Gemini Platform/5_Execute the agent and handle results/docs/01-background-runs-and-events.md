# Background Runs & Reason-Act Events

## Mandatory Background Execution
- Agent runs execute asynchronously; synchronous calls are **rejected** by the platform (`background=True` is required).
- `create(...)` returns immediately with `status="in_progress"` and a `run.id` handle; poll until `status="completed"`.
- **`store=True`**: Saves the run server-side so it is retrievable by `run.id` and chainable into multi-turn conversations.

```python
run = client.interactions.create(agent=AGENT, input=task, background=True, store=True)
run_id = run.id
```

## Reason-Act Loop Steps
Stored runs record an ordered sequence of steps:
- **`model_output`**: Model reasoning, plan, or final answer.
- **`function_call`**: Tool name and arguments chosen by the model.
- **`function_result`**: Tool output returned by the platform into context (think → act → observe).

## Safe Answer Extraction (Gotcha)
- A run can end with an **empty** `model_output` step.
- Scan backward rather than reading the last step blindly:

```python
for step in reversed(run.steps):
    if step.type == "model_output" and step.content and step.content[0].text:
        answer = step.content[0].text
        break
```
