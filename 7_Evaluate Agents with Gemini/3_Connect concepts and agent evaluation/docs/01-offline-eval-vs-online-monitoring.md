# Offline Evaluation vs. Online Monitoring

Gemini platform splits agent evaluation by lifecycle stage across two modes:

| Dimension | Offline Evaluation | Online Monitoring |
|---|---|---|
| **Data source** | Captured traces, captured sessions, or simulated sessions | Live production traffic sample |
| **Console trigger** | `Evaluation page > New experiment wizard` | `Evaluation page > Online monitors` tab |
| **Execution cadence** | **Ad-hoc** during development; **CI/CD scheduled** for regression gates | **Recurring schedule** in production |
| **When to use** | While building and testing pre-release logic *(Module 5 focus)* | Once serving real users to catch live drift *(Module 6 focus)* |
