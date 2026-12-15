# Trajectory Evaluation & Failure Root-Cause Categories

## 1. Why Final-Answer-Only Evaluation Misleads
- An agent that recovers from internal tool errors still passes final-answer checks while masking **fragile recovery**: inflated latency, higher token/tool cost, and high sensitivity to minor prompt or tool updates.

## 2. Three Trajectory Evaluation Signals
- **Golden trajectory alignment**: Measure exact sequence match, in-order action matches, tool/argument precision & recall, and mismatches vs a reference trajectory.
- **General trajectory characteristics**: Track total step counts, tool call counts, internal error rates, and step overhead.
- **Failure categorization**: Label internal breakages by type—**reasoning errors**, **tool misuse**, and **loop stagnation**—to rank hill-climbing priorities.
