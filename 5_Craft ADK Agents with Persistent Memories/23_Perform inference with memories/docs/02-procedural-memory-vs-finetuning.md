# Procedural Memory vs Fine-Tuning (RLHF)

| Dimension | Procedural Memory | Fine-Tuning / RLHF |
|---|---|---|
| Adaptation speed | **Fast, online** (immediate next-turn update) | **Slow, offline** training loop |
| Mechanism | Injects proven strategy/playbook into prompt (**in-context learning**) | Updates underlying neural model weights |
| Infrastructure | Memory Manager + prompt assembly only | Training datasets, GPU training, model rollout |
