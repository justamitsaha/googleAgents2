# Choosing an ADK `MemoryService` Implementation

| Dimension | `InMemoryMemoryService` | `VertexAiMemoryBankService` | `VertexAiRagMemoryService` |
|---|---|---|---|
| Persistence | None (lost on restart) | Yes (Gemini platform managed) | Yes (Knowledge Engine) |
| Extraction | Stores full conversation | LLM extracts & consolidates facts | Stores full conversation, indexed |
| Search | Basic keyword matching | Advanced semantic search | Vector similarity (Knowledge Engine) |
| Setup & Deps | Zero setup (default, no deps) | Low: GCP project, Agent Runtime, API | Medium: GCP project, Knowledge Engine, SDK |
| Best Use Case | Prototyping, local testing | Evolving personalized user memories | Retrieving raw transcripts alongside RAG corpora |
