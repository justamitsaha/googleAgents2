# Spec: Setting Up Memory Bank on Gemini Platform

## Architecture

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

## Scenarios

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
