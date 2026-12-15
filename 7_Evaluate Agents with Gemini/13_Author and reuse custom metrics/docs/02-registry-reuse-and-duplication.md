# Registry Reuse & Safe Metric Duplication

- **Define once, reuse everywhere**: Any Custom LLM or Custom code metric registered in the **Metric Registry** can be selected across both **offline evaluations** and **online monitors** without redefining criteria.
- **Create variants via Duplicate, never overwrite**: Existing experiments and scheduled online monitors may depend on a registered metric. Always **duplicate and edit** a metric under a new name rather than modifying an active metric in place.
