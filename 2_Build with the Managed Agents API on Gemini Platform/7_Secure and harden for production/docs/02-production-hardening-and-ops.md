# Production Hardening & Defensive Operations

## Hardening via REST `PATCH`
- Updating an agent is **REST-only** (`PATCH .../agents/<id>?update_mask=base_environment`).
- Always **resend existing `sources`** when updating `network.allowlist` under `update_mask=base_environment`.

```json
PATCH .../agents/cymbal-merch-analyst?update_mask=base_environment
{
  "name": "cymbal-merch-analyst",
  "base_environment": {
    "type": "remote",
    "sources": [ ... ],
    "network": {"allowlist": [{"domain": "*.cymbal.example"}]}
  }
}
```

- **Current-release gotcha**: Domain-level allowlisting (`*.cymbal.example`) is the target prod pattern, but the current release accepts **only** `{"domain": "*"}` and rejects specific hosts with `INVALID_ARGUMENT`.

## Platform Limits & Defensive Habits
- Design within platform bounds: max agent identifier length and `list` page size.
- **Use the result accessor**: Raises an error on failed creation instead of returning a half-formed object.
- **Log `usage`**: Capture token counts from every run for cost and latency telemetry.
- **Persist parsed step streams**: Retain tool observations + answers as an audit log explaining *"Why did the agent decide this?"*
