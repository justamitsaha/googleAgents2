# Authoring Custom LLM vs. Custom Code Metrics

Author custom metrics from **Metrics tab > New metric** whenever predefined metrics miss domain rules *(e.g., calm tone under customer pressure or strict tool schema structure)*:

| Metric Type | Grading Mechanism | Best Fit | Example |
|---|---|---|---|
| **Custom LLM metric** | Judge model evaluates against a rubric | Subjective criteria requiring judgment | Calm, professional support tone *(starts from **Sample** rubric: instruction, named criteria, rating-score ladder)* |
| **Custom code metric** | Deterministic Python check | Objective, repeatable pass/fail logic | Verifying a tool returned required structured JSON fields |

- **Decision rule**: Always pick a **Custom code metric** when a deterministic check can verify the answer; reserve judge models strictly for judgment calls. Both mix freely in one evaluation.
