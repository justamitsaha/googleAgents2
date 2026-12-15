# Autorater Fundamentals, Decision Tree & Anti-Patterns

## 1. Autorater Basics
- **Definition**: Foundation model scoring other outputs against an objective, human-calibrated rubric ("LLM-as-a-judge").
- **Why scale with autoraters**: Common cost reductions of **95%+**, turnaround in **seconds** vs days, and zero human staffing bottlenecks.
- **Temperature rule**: Run autoraters at **default generation temperature**; research shows setting `temperature=0` worsens alignment with human judgment and invalidates self-consistency checks.

## 2. Five-Step Method Decision Tree
1. Exhausted meaningful deterministic checks *(EM, JSON schema, math, regex)*? -> **No**: Use more **Deterministic Checks**.
2. Long-term live online production monitoring? -> **Yes**: Use **Autorater**.
3. Scale justifies rubric creation & calibration? -> **No**: Use **One-Time Evaluation**.
4. Can afford human annotation at target scale? -> **No**: Use **Autorater**.
5. Humans can label within timeline? -> **Yes**: Use **Human Computation**; **No**: Use **Autorater**.

- **Anti-patterns**: Never deploy an autorater to verify JSON validity, arithmetic/interest math, or regex-extractable fields.
