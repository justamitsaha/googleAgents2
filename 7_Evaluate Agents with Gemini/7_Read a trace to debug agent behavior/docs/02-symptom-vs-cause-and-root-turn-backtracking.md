# Symptom vs. Cause & Root-Turn Backtracking

## 1. Canonical Wrong-Product Failure (`"my instance is down"`)
- **Turn 1 (Root Cause)**: Calls `lookup_resource(type="compute")`—assuming Compute Engine without asking which product the user runs *(user actually has **Cloud SQL**)*.
- **Turn 2 (Propagation)**: Calls `get_logs(service="compute")` and surfaces Compute Engine logs.
- **Turn 3 (Symptom)**: Replies *"your VM looks healthy, try restarting it"*—a fluent but completely wrong final answer.

## 2. Backward Root-Turn Workflow
1. Start at the **symptom turn** *(failing final response)*.
2. Walk **backward upstream** turn by turn until reaching the earliest decision that forced the wrong path (**root turn**).
3. Translate the root turn into an **actionable fix** *(e.g., instruct the agent to ask a clarifying question before calling tools when intent is ambiguous)*.
