---
name: retail-decline-diagnosis
description: Procedure and scripts to rank worst-declining retail SKUs and diagnose stock vs demand root causes.
---

# Retail Decline Diagnosis Skill

## Procedure
1. Load regional Q3 sales JSON from `/.agent/data`.
2. Run `scripts/rank_declines.py` to sort SKUs by `change_pct` ascending and select the top 5 worst-declining products.
3. Query live inventory via the `inventory` MCP server for those 5 SKUs.
4. Classify root cause using `references/thresholds.md`.
