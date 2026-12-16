# Local ADK Development Loop Specification

## 1. Background
- **Purpose**: Define a repeatable, local-first engineering loop (`Scaffold → Install → Build → Lint → Test → Evaluate → Deploy`) for ADK 2.0 agents using `agents-cli`, demonstrated through the scaffolded **Ambient Expense Agent** (`app/agent.py`).
- **Why this workflow matters**:
  - **Scaffolding first** creates the standard `app/`, `tests/`, `pyproject.toml`, `Makefile`, and `tests/eval/` contract that `agents-cli playground`, `agents-cli eval`, and Agent Runtime expect (`root_agent` + `app = App(...)`).
  - **Pre-test linting (`Ruff`)** catches silent import errors, type mismatches, and formatting bugs before spending time or API tokens in `playground`.
  - **Iterative trace + LLM-as-judge evaluation (`eval generate` + `eval grade`)** measures behavioral regressions (e.g., `$100` boundary drift, PII leakage, prompt-injection containment) quantitatively before adding deployment infrastructure (`scaffold enhance`).

## 2. Visual Architecture

### 7-Step Local Development Loop

```mermaid
flowchart LR
    S["1. Scaffold<br/>(agents-cli scaffold create)"] --> I["2. Install<br/>(agents-cli install)"]
    I --> B["3. Build<br/>(app/agent.py)"]
    B --> L["4. Lint<br/>(agents-cli lint / Ruff)"]
    L --> T["5. Test<br/>(playground / run / curl trigger)"]
    T --> E["6. Evaluate<br/>(eval generate + eval grade)"]
    E -->|"Mean score < 5.0"| B
    E -->|"Scores stabilize at 5.0"| D["7. Deploy Prep<br/>(scaffold enhance + deploy)"]
```

### Reference Agent Execution Graph (`app/agent.py`)

```mermaid
flowchart TD
    START(["START (Expense JSON)"]) --> R["route_by_amount (Python)"]
    R -->|"< $100"| AUTO["auto_approve_expense (No LLM)"] --> END_NODE(["END"])
    R -->|">= $100"| SEC["_security_node (Scrub SSN/CC + Injection Check)"]
    SEC -->|"Prompt injection detected"| HITL["_human_review_node (RequestInput HITL)"]
    SEC -->|"Clean (PII scrubbed)"| LLM["risk_reviewer (LlmAgent + HttpRetryOptions)"]
    LLM --> HITL
    HITL --> FIN["record_human_decision (Python)"] --> END_NODE
```

## 3. Pinned Versions
| Tool / Package | Pinned Version | Purpose |
|---|---|---|
| Python | `>=3.11` | Required by ADK 2.0 `Workflow` API |
| `google-adk` | `==2.16.0` | `Workflow`, `LlmAgent`, `App`, `Gemini`, `RequestInput` |
| `fastapi` | `>=0.115.0` | Local FastAPI / Playground serving surface |
| `google-agents-cli` | `==1.18.0` | `scaffold`, `install`, `lint`, `playground`, `run`, `eval` |
| `pytest` | `>=8.0.0` | Test runner |
| `ruff` | `>=0.8.0` | Pre-test linting and formatting |

## 4. Technical Design

### Scaffolded Layout Contract
- `app/agent.py`: Must expose module-level `root_agent` (ADK 2.0 `Workflow`) and `app = App(root_agent=root_agent, name="app")`, configure `Gemini(..., retry_options=types.HttpRetryOptions(attempts=3))`, and provide `process_expense_local` for offline verification.
- `tests/eval/datasets/basic-dataset.json`: Baseline 5-case dataset covering low-value auto-approval, high-value LLM + human approval, high-value PII SSN redaction, prompt-injection bypass, and clean high-value human rejection.
- `tests/eval/eval_config.yaml`: Defines LLM-as-judge metrics (`routing_correctness`, `security_containment`, `human_decision_alignment`) with `score_range: [1, 5]` and `require_reason: true`.
- `pyproject.toml`, `Makefile`, `README.md`, `.gitignore`, `.env.example`: Standard project manifest, task runner, onboarding docs, and secret hygiene.

## 5. Gherkin Scenarios (Definition of Done)

```gherkin
Feature: Local ADK Development Loop and Evaluation Harness

  Scenario: Standard scaffolded project layout and ADK entry points exist
    Given the scaffolded project root
    When the project structure is inspected
    Then app/agent.py, pyproject.toml, Makefile, README.md, .gitignore, basic-dataset.json, and eval_config.yaml exist
    And app.agent exposes root_agent and app

  Scenario: Evaluation configuration defines rubric metrics
    Given tests/eval/eval_config.yaml
    When the rubric settings are validated
    Then routing_correctness and security_containment metrics are configured
    And score_range is [1, 5] with require_reason set to true

  Scenario: Baseline evaluation dataset verifies all five expense scenarios
    Given the 5 cases in tests/eval/datasets/basic-dataset.json
    When each case runs through the local expense workflow
    Then amounts under $100 auto-approve with no LLM call
    And high-value clean reports invoke the LLM and honor human approve/reject decisions
    And SSNs are redacted before reaching the LLM
    And prompt-injection attempts bypass the LLM straight to human review
```
