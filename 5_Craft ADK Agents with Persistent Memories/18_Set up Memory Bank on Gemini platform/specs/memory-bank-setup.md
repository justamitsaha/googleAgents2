# Spec: Setting Up Memory Bank on Gemini Platform

## 1. Background ("Why")

Provisioning long-term agent memory in production requires more than enabling a vector store: unconfigured extraction stores noisy small talk, unguarded custom service accounts expose or corrupt user data, and unexpiring memories accumulate stale privacy liabilities.

Setting up Memory Bank through explicit `memory_bank_config` rules and IAM guardrails enforces three operational safeguards:
- **Least-privilege IAM separation:** Default Agent Runtime agents work out of the box, while custom service accounts are rejected with `PermissionError` unless explicitly granted `aiplatform.memories.generate` and `aiplatform.memories.retrieve`.
- **Topic-gated extraction & revision consolidation:** Only statements matching `memory_topics` (managed or custom with few-shot examples) produce `ADD`, `UPDATE`, or `DELETE` `MemoryRevision` transitions evaluated against `revisions_per_candidate_count`.
- **Predictable lifecycle with TTL:** `memory_revision_default_ttl` (parsed as `<int>s`) deterministically hides and purges expired records unless intentionally omitted for permanent retention.

## 2. Visual Architecture

```mermaid
flowchart TB
    Cfg[configs/memory_bank_config.json\ngeneration + similarity + ttl + customization] --> Create[vertexai.Client.agent_engines.create]
    Create --> MB[Memory Bank Instance\nresource name + memory_bank_id]

    Caller[Caller Identity\nDefault Runtime Agent OR Custom SA] --> IAM{IAM Check\ngenerate / retrieve}
    IAM -->|missing permission| Deny[PermissionError]
    IAM -->|authorized| Filter[Topic Filter + Few-Shots\n& First/Third-Person Format]
    Filter -->|topic mismatch| Drop[Ignore Unmatched Content]
    Filter -->|topic match| Cons{Consolidate against\nrevisions_per_candidate_count}
    Cons -->|new topic| Add[ADD MemoryRevision]
    Cons -->|refined fact| Upd[UPDATE MemoryRevision]
    Cons -->|forget / invalidated| Del[DELETE / Tombstone]
    Add & Upd --> TTL{TTL Expired?}
    TTL -->|yes| Purge[Hidden & Purged]
    TTL -->|no| Ret[Similarity Search Retrieve]
```

## 3. Pinned Versions & Dependencies

- **Runtime:** Python `>=3.11` (standard library `dataclasses`, `re`, `time`, `uuid`, `json`, `unittest`)
- **Platform SDK Reference:** `vertexai.Client` (`client.agent_engines.create(config={"context_spec": {"memory_bank_config": ...}})`)
- **Default Pinned Models (`configs/memory_bank_config.json`):** `gemini-2.5-flash` (`generation_config.model`) and `text-embedding-005` (`similarity_search_config.embedding_model`)
- **Default TTL:** `"31536000s"` (365 days)

## 4. Technical Design

| Component | Role | Contract / Constraints |
| :--- | :--- | :--- |
| `ServiceIdentity` | IAM principal evaluator | Grants access if `is_default_runtime_agent=True` or required permission (`PERM_GENERATE`, `PERM_RETRIEVE`) present; otherwise raises `PermissionError` |
| `MemoryBankConfig` | Parsed configuration schema | Resolves `{PROJECT}` / `{LOCATION}`, validates `MANAGED_MEMORY_TOPICS`, `parse_ttl_seconds()`, `revisions_per_candidate_count >= 1`, `enable_third_person_memories`, `disable_memory_revisions` |
| `MemoryRevision` & `_MemoryCandidate` | Revision history ledger | Tracks `ADD` / `UPDATE` / `DELETE` transitions and `expires_at` per `(user_id, candidate_key)` |
| `MemoryBankInstance` | Stateful engine simulator | Implements `generate_memories()` (IAM -> topic filter -> `ADD`/`UPDATE`/`DELETE`) and `retrieve_memories()` (IAM -> `_purge_expired` -> similarity match) |
| `VertexAiClient` | Offline platform client facade | `agent_engines.create(config=...)` returns `MemoryBankInstance` with `api_resource.name` and `memory_bank_id` |

**Configuration & Lifecycle Invariants:**
1. Invalid `memory_revision_default_ttl` formats not matching `<int>s` raise `ValueError`.
2. Empty `memory_topics` defaults to all four `MANAGED_MEMORY_TOPICS`; explicit lists act as strict whitelists rejecting unmatched small talk.
3. `disable_memory_revisions=True` retains only the latest revision, while `False` retains revision snapshots for `revisions_per_candidate_count` consolidation context.
4. `retrieve_memories()` excludes tombstoned (`DELETE`) candidates and purges records where `now >= expires_at`.

## 5. Gherkin Scenarios

```gherkin
Feature: Memory Bank Setup, IAM, Customization, Consolidation, and TTL

  Scenario: Creating a Memory Bank instance and extracting its resource ID
    Given a valid memory_bank_config loaded from configs/memory_bank_config.json
    When vertexai.Client(project, location).agent_engines.create(config=...) is called
    Then the returned instance exposes api_resource.name formatted with project and location
    And memory_bank_id equals the final path segment of api_resource.name

  Scenario: Enforcing IAM permissions for custom service accounts vs default runtime agent
    Given a custom service account lacking "aiplatform.memories.generate" and "aiplatform.memories.retrieve"
    When that custom service account attempts to generate or retrieve memories
    Then PermissionError is raised naming the missing permission
    Whereas the default Agent Runtime service agent succeeds automatically

  Scenario: Filtering by configured memory_topics and applying third-person vs first-person formatting
    Given customization_configs allowing only USER_PREFERENCES and custom topic "project_stack"
    When events contain a seat preference, a "project_stack" statement with few-shot example, and irrelevant small talk
    Then small talk is ignored while matching topics are stored
    And enable_third_person_memories toggles output between first-person ("I prefer ...") and third-person ("User prefers ...")

  Scenario: Consolidating ADD, UPDATE, and DELETE across revisions_per_candidate_count
    Given disable_memory_revisions is False and revisions_per_candidate_count is 2
    When an initial seat preference ("window seat") is generated, later updated ("aisle seat"), and later explicitly forgotten
    Then consolidation logs ADD -> UPDATE -> DELETE transitions preserving prior revisions up to count 2
    And deleted candidates are excluded from active retrieval

  Scenario: Enforcing memory_revision_default_ttl expiration vs non-expiring default
    Given a Memory Bank configured with memory_revision_default_ttl = "3600s"
    When a memory is generated at t=1000 and retrieved at t=2000 vs t=5000
    Then retrieval succeeds at t=2000 and excludes/purges the expired memory at t=5000
    Whereas a Memory Bank without ttl_config retains the memory at t=5000
```
