# Memory Anatomy, Knowledge Types, Derivation, Scope & Modality

## 1. Anatomy of a Memory *(Descriptive, Not Predictive)*
- **Content** *(framework-agnostic)*:
  - **Structured**: Universal `dict` / JSON adhering to a developer schema (e.g., `{"seat_preference": "Window"}`).
  - **Unstructured**: Natural-language statement capturing an interaction/topic (e.g., `"The user prefers a window seat."`).
- **Metadata**: Simple string fields carrying memory ID, owner/`scope`, and origin/content labels.

## 2. Knowledge Classification
- **Semantic** (*"What is true"*): General facts/domain knowledge independent of timelines or users.
- **Episodic** (*"What happened"*): Timeline-bound experiences, past interactions, and user events.
- **Procedural** (*"How to do it"*): Action sequences, workflows, and tool-use patterns.

## 3. Creation & Location Axes
- **Derivation**: **Explicit** (direct command: *"Remember my anniversary..."*) vs **Implicit** (inferred from natural conversation).
- **Extraction location**: **Internal** (inside agent framework; simpler features) vs **External** (dedicated service such as Gemini Memory Bank, Mem0, Zep offering semantic search, entity extraction, and auto-summarization).

## 4. Scopes & Multimodal Modes
- **Scopes**: **User-level** (`user_id`, cross-session), **Session-level** (single-session compaction), **Application-level** (shared global knowledge/instructions).
- **Multimodal memory**:
  - **From multimodal source** *(common)*: Process image/audio/video -> store **textual insight** only.
  - **With multimodal content** *(advanced)*: Store/reference the **non-textual media** (`inline_data` / `file_data`) directly inside the memory record.
