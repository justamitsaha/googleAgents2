# BigQuery Agent Analytics Plugin (Second Destination)

Stream raw ADK telemetry alongside standard Cloud Trace export into a BigQuery data warehouse for SQL joins, custom metrics, and long-term retention:

- **Wiring**: Import `BigQueryAgentAnalyticsPlugin` from `google.adk.plugins.bigquery_agent_analytics_plugin` and pass `plugins=[plugin]` to `InMemoryRunner` or your app.
- **Schema created on first use**:
  - Day-partitioned `agent_events` table.
  - Flat views per event type (e.g., `v_llm_request`, `v_tool_completed`).
- **Correlation**: Uses BigQuery Storage Write API with the exact same `trace_id` as Cloud Trace on agent runtime.
- **Fault tolerance**: Non-blocking; if BigQuery is unavailable, errors are logged without failing the agent turn.
- **Requirements**: ADK 2.x `bigquery-analytics` extra; IAM roles `roles/bigquery.jobUser` *(project)* and `roles/bigquery.dataEditor` *(dataset)*.
