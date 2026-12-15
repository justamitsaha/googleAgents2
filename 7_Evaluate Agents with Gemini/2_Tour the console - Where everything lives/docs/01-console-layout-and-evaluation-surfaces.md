# Console Layout & Split Evaluation Surfaces

Everything lives under **Google Cloud console > Agents**.

## 1. Per-Deployment Home Base (`Deployments > gcp_support_agent`)
- Key tabs: `Dashboard`, `Revisions`, `Traces`, `Identity`, `Evaluation`.
- **`Evaluation` tab (per-deployment)**: Charts quality trends **after** online monitors start running; used to read trends, not trigger runs.

## 2. Separate `Evaluation` Page (Control Center)
Where you create, manage, and launch evaluations across three specialized tabs:
- **`Experiments`**: Launch offline evaluation runs and review run reports.
- **`Metrics`**: Define and reuse grading rules applied by experiments and monitors.
- **`Online monitors`**: Configure scheduled jobs scoring samples of live production traffic.
