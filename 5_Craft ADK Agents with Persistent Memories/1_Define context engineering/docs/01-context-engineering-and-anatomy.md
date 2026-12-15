# Context Engineering & Context Anatomy

## Prompt vs Context Engineering
- LLMs are stateless; every API call sees only its single context window.
- **Prompt engineering**: Crafts static system instructions.
- **Context engineering**: Dynamically assembles a state-aware payload per turn (instructions, history, retrieved evidence) so the model receives **no more and no less** than the relevant context.

## Three Categories of Context Anatomy
1. **Behavioral guidance** (dictates how to reason/act): system instructions, tool schemas, few-shot examples.
2. **Substantive evidence** (facts to reason over): long-term memory, RAG/external knowledge, tool outputs, sub-agent outputs, artifacts.
3. **Immediate task** (grounds current turn): conversation history, temporary state/scratchpad, current user prompt.

## Why Not Include Everything
- **Cost & latency**: Massive payloads slow down inference and raise token cost.
- **Context rot**: Longer prompts degrade model attention to critical facts.
- **Mitigation**: Dynamically compress history by summarizing older messages and pruning irrelevant details.
