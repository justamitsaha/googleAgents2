# Memory Consolidation: Problems Solved & 3-Step Workflow

## 1. Four Problems Consolidation Solves
- **Information duplication**: Equivalently phrased facts across sessions (e.g., *"flight to NYC"* vs *"trip to New York"*) merge instead of duplicating.
- **Conflicting information**: Temporal state changes supersede contradicted facts instead of keeping both.
- **Information evolution**: Coarse facts absorb nuance over time (e.g., *marketing interest* -> *leading Q4 marketing campaign*).
- **Relevance decay**: Stale or low-confidence entries are pruned via newer-fact priority or TTL expiration.

## 2. Three-Step Consolidation Workflow
1. **Perform retrieval & candidate selection**: Fetch semantically similar existing memories as consolidation candidates.
2. **Execute LLM-driven analysis**: Compare candidates with new insights to choose `ADD`, `UPDATE`/`MERGE`, or `DELETE`, bounded by metadata eligibility rules.
3. **Execute transaction**: Commit atomic store mutations alongside provenance metadata.
