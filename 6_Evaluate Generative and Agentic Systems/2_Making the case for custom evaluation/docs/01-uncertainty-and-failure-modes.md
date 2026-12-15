# Generative AI Uncertainty & Failure Modes

## 1. Three Core Evaluation Challenges
- **Stochasticity (non-determinism)**: Identical prompts yield varied phrasing each run -> exact string matching fails; evaluations need flexible correctness criteria.
- **Capability variability ("ragged edge" / "jagged frontier")**: Models excel at complex tasks yet fail unexpectedly on related or simpler ones (e.g., writing code that passes tests while lacking readability/maintainability).
- **The oracle problem**: Open-ended tasks (summarization, email drafting) lack a single ground-truth output, making rigid programmatic assertions infeasible.

## 2. Three Failure Modes Caught by Custom Evaluation
- **Hallucinations**: Factually incorrect assertions phrased with high confidence.
- **Sycophancy**: Agreeing with false user premises or biases to appear helpful instead of staying accurate.
- **Instruction drift**: Gradually violating system constraints across multi-turn conversations.

## 3. Why Quantitative Metrics Matter
- Without structured evals, prompt edits, model swaps, and guardrails risk fixing one behavior while silently breaking another.
