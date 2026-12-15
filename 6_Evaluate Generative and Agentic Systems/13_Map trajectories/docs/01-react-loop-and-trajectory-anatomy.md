# ReAct Loop & Trajectory Anatomy

A **trajectory** is the chronological log of internal steps an agent takes to answer a request—making reasoning steerable and debuggable beyond the final text reply.

## 1. The ReAct Reasoning Cycle
1. **Question**: User submits prompt.
2. **Thought**: Model plans next reasoning step.
3. **Action**: Model invokes a tool, API, or subagent.
4. **External system -> Observation**: Environment returns data back to the model.
5. **Cycle or resolve**: Repeat `Thought -> Action -> Observation` until enough evidence exists -> emit **Final answer**.

*(Serving platforms may interrupt thinking-token generation mid-stream to inject fresh context, but logical plan -> act -> adapt flow remains unchanged.)*

## 2. Example 7-Step Sales Trajectory
1. **Thought**: Determine yesterday's date, then query sales history.
2. **Action**: `calculate_date_offset(days=1)`
3. **Observation**: `"2026-01-26"`
4. **Thought**: Query sales for `A17` on `"2026-01-26"`.
5. **Action**: `historical_sales({"item_id": "A17", "date": "2026-01-26"})`
6. **Observation**: `4882`
7. **Final answer**: `"Yesterday, January 26, 2026, sales of item A17 were 4882 units."`
