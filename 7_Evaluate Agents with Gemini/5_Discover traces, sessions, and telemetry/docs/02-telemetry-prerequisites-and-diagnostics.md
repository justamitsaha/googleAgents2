# Telemetry Prerequisites & Empty-Result Diagnostics

## 1. One-Time Capture Setup (Per Agent)
- **Cloud Trace enabled** on the deployed agent runtime (source from which the platform reads spans).
- **Cloud Storage bucket (`gs://...`)** configured for evaluation outputs *(console pre-fills it after first entry)*.
- **SDK additions** *(if using Gemini platform SDK)*: configured environment variables, `gcloud` CLI installed, and GCP Project access.

## 2. Why Telemetry Fuels Everything
- Every Quality Flywheel stage reads **recorded telemetry**, never live ephemeral calls:
  - Scenario simulation uses a registered agent.
  - Offline evaluation and issue clustering read recorded traces & trace verdicts.
  - Online monitoring samples recorded production traces on a schedule.
- **Diagnostic rule**: An **empty evaluation result (`0` scores / `0` counts on Dashboard)** indicates a **telemetry gap** (Cloud Trace disabled or uncaptured), never a clean pass.
