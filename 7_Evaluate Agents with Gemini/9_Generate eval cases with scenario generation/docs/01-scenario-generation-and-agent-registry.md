# Scenario Generation & Agent Registry Versions

## 1. Starting from `Simulate sessions`
- **Traces / Sessions options**: Evaluate historical telemetry you already captured.
- **`Simulate sessions` (New experiment)**: Reads **agent instructions**, **tool definitions**, and **generation guidance** *(short text describing target behaviors and edge cases)* to generate a candidate table of synthetic eval cases aligned with actual capabilities.

## 2. Why Simulation Targets `Agent Registry` Versions
- **Immutable snapshot**: An **agent version** in the Agent Registry freezes `instructions + tools + model` together.
- **Prerequisite**: At least one registered agent version is required before simulation can run.
- **Reproducible comparisons**: Updating the agent creates a new version (`v2`), enabling apples-to-apples comparison against `v1` on the exact same eval cases.
