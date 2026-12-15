# Spec: Memory Consolidation Engine

## Architecture

```mermaid
flowchart TB
    Req[GenerateMemories Request\nallowed_topics + metadata + strategy] --> Filter[Filter Extraction by allowed_topics]
    Filter --> Cand[1. Retrieve Similar Candidates]
    Cand --> Strategy{2. metadata_merge_strategy}
    Strategy -->|MERGE / OVERWRITE| Elig[All Semantic Candidates Eligible]
    Strategy -->|REQUIRE_EXACT_MATCH| Exact{Metadata Equal?}
    Exact -->|No| AddNew[Keep Candidate Untouched -> ADD Separate Memory]
    Exact -->|Yes| Analyze
    Elig --> Analyze[LLM Analysis: Dedup / Conflict / Evolution / Decay]
    Analyze --> Tx[3. Transactional Commit\nADD / UPDATE / DELETE + Metadata + Provenance]
```

## Scenarios

```gherkin
Feature: Memory Consolidation, Metadata Merge Strategies, and Topic Restriction

  Scenario: Deduplicating paraphrased facts into one consolidated memory
    Given an empty Memory Bank for user "u1"
    When events generate "I need a flight to NYC" and later "I'm planning a trip to New York"
    Then candidate selection links the semantic NYC/New York concepts
    And only one consolidated travel destination memory exists in the store

  Scenario: Resolving conflicts and evolving nuances across updates
    Given user "u1" previously stored an interest in general marketing
    When a new event states "Actually leading the Q4 marketing launch project"
    Then consolidation executes UPDATE on the existing marketing candidate preserving provenance
    When a contradictory update supersedes seat or preference state
    Then conflicting state is replaced rather than stored alongside old contradictions

  Scenario: Enforcing MERGE, OVERWRITE, and REQUIRE_EXACT_MATCH metadata strategies
    Given an existing memory carrying metadata {"env": {"string_value": "prod"}, "owner": {"string_value": "sales"}}
    When updated under "MERGE" with {"reviewed": {"bool_value": True}}
    Then metadata retains "env", "owner", and "reviewed"
    When updated under "OVERWRITE" with {"tier": {"string_value": "gold"}}
    Then metadata contains ONLY {"tier": {"string_value": "gold"}}
    When updated under "REQUIRE_EXACT_MATCH" with non-matching metadata {"tier": {"string_value": "silver"}}
    Then the original memory stays untouched and a separate memory is created

  Scenario: Restricting extraction with per-request allowed_topics
    Given input containing personal info, travel destination, and custom business_feedback
    When generate is called with allowed_topics=[USER_PERSONAL_INFO, custom "business_feedback"]
    Then ONLY personal info and business_feedback memories are extracted while travel destination is skipped

  Scenario: Pruning decayed memories past TTL expiration
    Given a consolidated memory created at t=100 with TTL=500s
    When candidate selection runs at t=700
    Then expired entries are pruned and excluded from active retrieval and transactions
```
