# Pillar 3: Global Data Consistency & Multi-Region Replication

## 1. Single Logical Store Over Internal Multi-Region Replication
- Global workloads require low-latency regional reads and high availability backed by multi-region replication.
- **Why client-side replication fails**: Consolidation needs a single, transactionally consistent state view to merge or prune conflicting memories safely.
- **Production pattern**: Offload replication internally to the memory service (e.g., Memory Bank on Gemini platform), exposing one consistent logical datastore to agent developers while syncing replicas across regions automatically.
