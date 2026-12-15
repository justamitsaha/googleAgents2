# Autorater Biases, Calibration & Self-Consistency

## 1. Three Systematic Biases & Mitigations
- **Position bias**: Favors first/last slot in pairwise prompts -> mitigate via **position swapping** across multiple runs and tracking slot position in analysis.
- **Verbosity bias**: Prefers longer wordy answers even with fluff or errors -> apply **verbosity penalties** / length normalization.
- **Self-preference bias**: Favors outputs from its own model family -> use a **multi-model judge panel** or cross-family judge.

## 2. Five-Step Calibration Workflow
1. Compile representative dataset of inputs and outputs.
2. Achieve strong **human annotator agreement** on the rubric first (unvalidated rubrics break autoraters).
3. Run the autorater with the validated rubric.
4. Measure human-vs-autorater alignment.
5. Restrict autorater scope only to reliable dimensions or hill-climb the rubric/judge.

## 3. Self-Consistency Fallback *(When Human Calibration Is Impractical)*
- Run the autorater **5–10 times** at default (`!= 0`) temperature on the same dataset: high agreement -> usable; high variance -> audit disagreements and revise the rubric (`temperature=0` makes repeated runs artificially identical and useless).

## 4. Core Tradeoff
- **Humans calibrate the autorater; the autorater scales** — but lacks genuine comprehension and suffers drift over time, requiring ongoing periodic human audits.
