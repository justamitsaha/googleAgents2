# Spec: Memory Anatomy, Organization Patterns, and Ingestion Mechanics

## Architecture

```mermaid
flowchart TB
    Events[Raw / Multimodal Events\ntext + inline_data + file_data] --> Ingest{Trigger Mode}
    Ingest -->|GenerateMemories\nimmediate| Ext[Memory Bank LLM Extractor]
    Ingest -->|IngestEvents\nevent_count rule + event_id dedup| Buf[(Stream Buffer)] -->|threshold reached| Ext

    Ext --> Org{Organization Pattern}
    Org -->|Structured Profile| Prof[(Schema Store: user-profile\nretrieve_profiles)]
    Org -->|Collections| Coll[(Natural Language Memories\nretrieve)]
    Org -->|Rolling Summary| Roll[(Single Evolving Summary)]
```

## Scenarios

```gherkin
Feature: Memory Anatomy, Schemas, Triggered Ingestion, Scopes, and Modality

  Scenario: Structured user profile consolidation and enum validation via retrieve_profiles
    Given an Agent Engine configured with structured_memory_configs schema id "user-profile" including job_status Literal enum
    When events state name="Maya", technical_stack="ADK, Python", expertise_level="Senior", job_status="full_time"
    And later an update event revises job_status="student"
    Then retrieve_profiles returns one consolidated profile with job_status="student" and technical_stack="ADK, Python"
    And invalid enum values outside {"unemployed", "part_time", "full_time", "student"} are rejected

  Scenario: Collections vs Rolling Summary organization and Retrieve default behavior
    Given events covering two interactions plus an explicit "Remember: release freeze Friday"
    When generated into Memory Bank
    Then retrieve returns multiple self-contained collection records tagged explicit or implicit without returning the structured profile
    And rolling summary maintains a single evolving consolidated narrative across interactions

  Scenario: IngestEvents deduplicates by event_id and fires extraction when event_count is reached
    Given stream "my-custom-stream" with generation_trigger_config event_count=3
    When ingest_events receives "event-1" twice and then "event-2"
    Then total unique buffered events equal 2 and generation has NOT triggered yet
    When "event-3" arrives reaching event_count=3
    Then extraction runs automatically and clears the pending stream buffer

  Scenario: Isolating memory scopes across user, session, and app levels
    Given memories saved under user scope {"user_id": "123"}, session scope {"session_id": "s1"}, and app scope {"app_id": "partner_app"}
    When retrieving with scope {"user_id": "123"} vs {"session_id": "s2"} vs {"app_id": "partner_app"}
    Then each scope returns strictly matching records while app scope stays visible globally

  Scenario: Multimodal source insights vs retaining multimodal content
    Given an event containing text "This is my dog" and file_data "gs://cloud-samples-data/generative-ai/image/dog.jpg"
    When ingested in source_only mode
    Then the created memory holds a derived textual insight with zero stored binary media references
    When ingested in retain_media mode
    Then the created memory retains the multimodal file_uri and mime_type reference directly
```
