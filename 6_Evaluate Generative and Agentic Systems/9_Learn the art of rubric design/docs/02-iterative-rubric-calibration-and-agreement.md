# Iterative Rubric Calibration & Measuring Agreement

## 1. Five-Step Rubric Iteration Loop *(SME / Dev / PM Led)*
Never delegate initial rubric authoring to generic crowdsourced pools; iterate internally with domain experts first:
1. **Draft pilot rubric**: Write operational criteria tied to system goals.
2. **Expert annotation**: Have SMEs grade a small sample batch independently (~a few hours).
3. **Analyze disagreements**: Measure where raters diverge -> if agreement is high, **Step 4**; if low, **Step 5**.
4. **Scale up annotation**: Expand annotation across the full dataset.
5. **Refine rubric**: Rewrite vague rules, add clarifying anchors, and return to **Step 2**.

## 2. Validating Agreement Beyond Percent Agreement
- Always test with **naive annotators** who did not help write the rubric.
- Why raw percentage agreement misleads (biases toward middle ratings and hides severe errors):
  - **Disagreement severity**: A `1` vs `5` mismatch is far worse than `4` vs `5`; use severity-weighted agreement *(e.g., quadratic weighted kappa)*.
  - **Individual annotator biases**: Identify raters skewed consistently lenient or harsh.
  - **Rating commonality**: High concentration in middle scores inflates raw percent matches.
