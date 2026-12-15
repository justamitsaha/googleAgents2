# 3D Retrieval Scoring & Advanced Refinement Tradeoffs

## 1. Scoring Dimensions (Beyond Vector-Only Search)
- Relying exclusively on vector similarity returns outdated or trivial facts; combine three signals:
  - **Relevance**: Semantic similarity / embedding `distance` to current prompt.
  - **Recency**: Creation/update freshness.
  - **Importance**: Intrinsic criticality assigned during generation.

## 2. Accuracy Refinements vs Latency & Cost
- **Query rewriting**: LLM disambiguates/expands vague queries (+1 LLM call latency/cost).
- **Reranking**: Broad candidate fetch followed by LLM re-scoring (+LLM latency/cost).
- **Specialized retrievers**: Fine-tuned embedding/retriever models (labeled data + training cost).
- **Caching mitigation**: Cache expensive retrieval outputs so identical follow-up queries skip LLM/embedding round-trips.
