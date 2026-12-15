# Spec: Memory Retrieval, 3D Ranking, Refinements, and Timing Modes

## Architecture

```mermaid
flowchart TB
    Turn[Incoming User Turn] --> Mode{Retrieval Timing}
    Mode -->|Proactive: PreloadMemoryTool /\nbefore_model_callback| Auto[Fetch + Inject System Instruction]
    Mode -->|Reactive: LoadMemoryTool /\ncustom load_memory| Decide{Agent Needs Memory?}
    Decide -->|No| Skip[Skip Retrieval Latency]
    Decide -->|Yes (+1 tool hop)| ToolCall[tool_context.search_memory]

    Auto & ToolCall --> Cache{Cache Hit?}
    Cache -->|Yes| Fast[Return Cached Results]
    Cache -->|No| Pipe[Query Rewrite -> Filter OR-of-ANDs\n-> Score Relevance + Recency + Importance -> Rerank]
    Pipe --> Fast
```

## Scenarios

```gherkin
Feature: Memory Retrieval Methods, 3D Scoring, Refinements, and Timing

  Scenario: Executing get, list, retrieve_profiles, and OR-of-ANDs filter_groups
    Given Memory Retrieval storage with user "123" structured profile and 3 tagged collection memories
    When get, list, retrieve_profiles, and retrieve with 2 OR filter_groups (each having AND filters) are called
    Then get fetches the exact memory, list paginates all memories, retrieve_profiles returns the profile dict
    And retrieve evaluates (A AND B) OR (C) cleanly across filter_groups

  Scenario: 3D scoring (Relevance + Recency + Importance) outperforms pure vector similarity
    Given an older, trivial flight-mention memory with high keyword match and a recent high-importance allergy memory
    When retrieving with vector-only weights vs balanced 3D weights (relevance + recency + importance)
    Then pure vector similarity ranks the trivial old match first while balanced 3D weights elevate the recent critical memory

  Scenario: Applying query rewriting, LLM reranking, and caching mitigation
    Given a vague query "desk setup" and enabled query_rewriter + reranker + RetrievalCache
    When retrieval runs the first time vs a repeated identical request
    Then first execution invokes query rewriter + reranker and populates cache
    And the second identical request returns cached results with zero extra LLM calls

  Scenario: Comparing Proactive PreloadMemoryTool and before_model_callback injection
    Given user "123" has stored memories in scope {"user_id": "123", "app_name": "app"}
    When Proactive agent handles a turn via before_model_callback
    Then llm_request.config.system_instruction is augmented with user facts automatically even when unrelated

  Scenario: Comparing Reactive LoadMemoryTool / custom load_memory on memory vs chitchat turns
    Given a Reactive agent whose custom load_memory docstring advertises stored dietary preferences
    When answering chitchat "What is 2 + 2?"
    Then memory retrieval count equals 0
    When answering "What food should I order for dinner?"
    Then the agent invokes load_memory and incorporates retrieved dietary preference
```
