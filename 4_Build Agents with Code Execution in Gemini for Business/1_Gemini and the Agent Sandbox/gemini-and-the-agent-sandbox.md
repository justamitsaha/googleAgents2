# Gemini and the Agent Sandbox

## Purpose of This Document

Language models excel at reasoning and planning, but they stumble on exact arithmetic, multi-row aggregations, and dynamic chart or data transformations. Generating and executing Python or JavaScript on the fly solves that—yet executing model-generated code shaped by untrusted user prompts inside your production application server opens a dangerous security hole.

**The purpose of this document** is to explain *where* the **Agent Sandbox** fits inside the Gemini platform's four pillars, *why* **Trusted Agent Runtime** must stay strictly separated from **Isolated Agent Sandboxes**, how **Agent Engine** manages sandbox modes (`code_execution`, `computer_use`) and the **14-day TTL**, and how the three isolation guarantees are modeled and verified offline in this folder.

### What This Document Covers
1. **Why Untrusted Generated Code Needs Isolation & The Four Platform Pillars**: Where Agent Runtime, Memory Bank, Sessions, and Agent Sandbox sit in the Scale pillar.
2. **Trusted Runtime vs. Isolated Sandbox & Modes**: Agent Engine ownership, `code_execution` vs. `computer_use`, and the 14-day lifecycle limit.
3. **The Three Isolation Guarantees**: Blocking host env/network access, cross-sandbox leakage, and runtime package installs beyond the 125+ pre-installed libraries.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`sandbox_architecture.py`](sandbox_architecture.py), [`portfolio_sandbox_demo.py`](portfolio_sandbox_demo.py), and [`tests/test_sandbox_architecture.py`](tests/test_sandbox_architecture.py).
5. **Local Verification**: Running the offline trust-boundary tests and portfolio demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for isolating generated code execution safely.

---

## 1. Why Untrusted Code Needs Isolation & Gemini's Four Pillars

Enterprise agents frequently need exact numeric computation and data slicing that LLM token prediction cannot guarantee. However, any code synthesized by a model during an interaction is influenced by user inputs and external files—making it **untrusted** by definition.

The solution is architectural separation: keep your **Trusted Agent Runtime** (orchestration, credentials, reviewed tools) completely separate from **ephemeral, isolated Agent Sandboxes**.

### Gemini Platform's Four Pillars (April 2026)

| Pillar | Purpose | Key Components |
|---|---|---|
| **Build** | Author & orchestrate agents | Agent Studio (low-code), ADK (code-first), Sub-agents, Model Garden templates, Batch/event-driven support |
| **Scale** | Run production workloads | **Agent Runtime**, **Agent Memory Bank** (vector cross-session recall), **Agent Sessions** (turn state), **Agent Sandbox** |
| **Govern** | Security & compliance | Agent Identity, Agent Registry, Agent Gateway, Anomaly Detection, Threat Detection, Security Dashboard |
| **Optimize** | Test & improve quality | Agent Simulation, Agent Evaluation, Observability, Agent Optimizer |

---

## 2. Trusted Agent Runtime vs. Isolated Agent Sandbox

```mermaid
flowchart LR
    subgraph TRUSTED["Trusted Domain: Agent Runtime"]
        RT["Agent Logic & Reviewed Tools"]
        MEM["Agent Memory Bank + Agent Sessions"]
        SEC["Host Credentials & Internal Services"]
    end

    ENG["Agent Engine (Top-Level Container Resource)"] --> SBX1["Sandbox A: code_execution (<= 14d TTL, 125+ fixed libs)"]
    ENG --> SBX2["Sandbox B: code_execution (Isolated FS/State)"]
    RT -->|"Send untrusted generated code"| SBX1
    SBX1 -.->|"Blocked: No host env, no network, no pip install, no cross-sandbox read"| SEC
```

### Scale Lifecycle & Modes
- **Agent Engine (Parent Resource):** Top-level container resource created **before** any sandboxes; owns and tracks all sandboxes across their lifecycle.
- **Agent Sandbox (Ephemeral Child):** Isolated execution workspace retaining state for **up to 14 days**, after which it is cleaned up.
- **Two Supported Modes:**
  - **`code_execution`:** Sandboxed Python (or JavaScript) interpreter for math, data analysis, and chart generation.
  - **`computer_use`:** Sandboxed browser environment for web UI automation.

### Trust Boundary Comparison

| Dimension | Agent Runtime (Trusted) | Agent Sandbox (Isolated) |
|---|---|---|
| **Code origin** | Developer-authored, reviewed, deployed | Model-synthesized on the fly from user input/data |
| **Access** | Infrastructure, tools, Memory Bank, Sessions | No network, limited filesystem, no host env/services |
| **Failure impact** | Production system risk | Contained script failure; runtime stays intact |

---

## 3. Three Isolation Guarantees

1. **No host or network reachability:** Attempts by generated code to inspect host environment variables (`os.environ`), reach internal services, or open outbound sockets fail at the sandbox boundary.
2. **Cross-sandbox & tenant isolation:** Every sandbox has its own private filesystem and state—even two sandboxes created under the same `AgentEngine` cannot view or read each other's files.
3. **Fixed pre-installed libraries:** The sandbox ships with **125+ fixed packages** (including NumPy, Pandas, Matplotlib, and scikit-learn) and provides **no ability to install extra packages** (`pip install` / `npm install` are blocked), keeping execution deterministic and closing supply-chain vectors.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the `AgentEngine` lifecycle and trust boundary in pure Python:

1. **Trust Boundary Simulator ([`sandbox_architecture.py`](sandbox_architecture.py)):**
   - `AgentEngine` owns provisioned sandboxes (`provision_sandbox(mode, owner_id, now)`), enforcing `MAX_SANDBOX_TTL_DAYS = 14` via `cleanup_expired()`.
   - `AgentSandbox` validates `VALID_SANDBOX_MODES = ("code_execution", "computer_use")`, isolates virtual files per `sandbox_id`, and executes untrusted Python inside a restricted namespace (`_ALLOWED_SANDBOX_MODULES` + `_SAFE_BUILTINS`) that raises `SandboxSecurityError` on `pip install`, `os`, `socket`, or `urllib`.
   - `TrustedAgentRuntime` holds `runtime_secrets`, `memory_bank`, and `sessions`, forwarding untrusted code into an isolated sandbox without leaking host secrets.
2. **Portfolio CSV Demo ([`portfolio_sandbox_demo.py`](portfolio_sandbox_demo.py)):**
   - Runs legitimate CSV math (`portfolio.csv` → `total_value_usd: 7427.0`, `avg_return_pct: 0.3`) inside an isolated sandbox, then runs adversarial `import os; os.environ.get("PROD_DB_PASSWORD")` and proves `SandboxSecurityError` blocks it while `runtime_secrets` remain intact.
3. **1-to-1 Gherkin Verification ([`tests/test_sandbox_architecture.py`](tests/test_sandbox_architecture.py) & [`specs/sandbox-trust-boundary.md`](specs/sandbox-trust-boundary.md)):**
   - Validates `AgentEngine` ownership + 14-day TTL cleanup, CSV analysis with pre-installed modules, blocking `os.environ` / `socket` / `urllib` / `pip install`, cross-sandbox file isolation, and strict mode validation.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and portfolio sandbox demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the portfolio trust-boundary demo:** `python portfolio_sandbox_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When adding dynamic code execution or browser automation to a new agent project:

1. **Never `exec()` model-generated code in your trusted runtime:** Route all model-synthesized Python/JS to an isolated `AgentSandbox` owned by an `AgentEngine` resource.
2. **Keep secrets and Memory Bank solely on the trusted side:** Pass only the explicit input files or arguments needed into the sandbox—never host environment variables or service-account keys.
3. **Design scripts around the fixed 125+ package set:** Rely on pre-installed scientific/data libraries (NumPy, Pandas, Matplotlib, scikit-learn) instead of runtime `pip install`.
4. **Plan around the 14-day TTL & per-sandbox isolation:** Treat sandbox storage as ephemeral (<= 14 days) and persist durable outputs back into your trusted session/storage layer.
5. **Write negative boundary tests offline:** Test blocked env-var reads, blocked network sockets, blocked package installs, and cross-sandbox isolation in `unittest` before going live.
