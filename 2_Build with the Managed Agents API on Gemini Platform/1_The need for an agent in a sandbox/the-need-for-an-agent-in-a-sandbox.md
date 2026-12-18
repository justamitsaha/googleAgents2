# The Need for an Agent in a Sandbox

## Purpose of This Document

Giving an AI agent a terminal and access to company data introduces an immediate security dilemma: if the model can write and execute arbitrary code, what stops a buggy script or prompt injection from reading unrelated buckets, leaking API tokens, or calling external URLs?

**The purpose of this document** is to explain *why* an **infrastructure-first managed sandbox** exists on the Gemini platform, how it differs from code-first ADK runtimes, how its **zero-ambient-credential security boundary** protects enterprise data and external systems, and how these ideas power the **Cymbal Retail Umbrella Diagnosis** reference implementation in this folder.

### What This Document Covers
1. **The Hero Task & Enterprise Security Dilemma**: Why real-world analytical agents need code execution, storage mounts, live API reachability, and strict isolation.
2. **Code-First (ADK) vs. Infrastructure-First (Managed Agents API)**: How to choose the right runtime model for your workload.
3. **Inside the Managed Sandbox**: Persistent compute, preloaded toolchains, the 6-layer security boundary, IAM separation, and the 7-day rolling TTL + `env_id` collaboration model.
4. **End-to-End Walkthrough of the Reference Implementation**: Mapping every rule to [`configs/sandbox-policy.json`](configs/sandbox-policy.json), [`sandbox_boundary.py`](sandbox_boundary.py), [`cymbal_analyzer.py`](cymbal_analyzer.py), and [`tests/test_sandbox_principles.py`](tests/test_sandbox_principles.py).
5. **Local Verification**: Running the offline boundary tests and Cymbal Retail demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for designing sandboxed agents and security policies before touching cloud infrastructure.

---

## 1. The Hero Task & Enterprise Security Questions

Consider a realistic enterprise request for **Cymbal Retail**:
> *"Umbrella sales dropped 18% last quarter in the Northeast. Pull Q3 sales, find the five worst-declining products, check current inventory, and tell me whether it's a demand problem or a stock problem."*

An LLM alone cannot answer this reliably. Fulfilling it requires four pieces of infrastructure working together:
1. **A code execution environment** (to parse sales files, sort declines accurately, and cross-reference inventory without hallucinated math).
2. **Access to Cymbal's storage/data** (Q3 Northeast sales records).
3. **Reachability to a live inventory system** (an internal API or MCP server returning current on-hand stock).
4. **Scoped credentials** to access both systems safely.

The moment you wire those four pieces together, enterprise security teams ask three non-negotiable questions:
- **Where does data sit?**
- **What can the agent touch on disk or in storage?**
- **What can the agent reach on the network?**

A managed sandbox answers all three by placing the security perimeter *around* the container before the agent writes its first line of code.

---

## 2. Code-First vs. Infrastructure-First

Before building, decide whether your project fits a **Code-First** or **Infrastructure-First** runtime model:

| Dimension | Code-First (Developer Frameworks / ADK) | Infrastructure-First (Managed Agents API) |
|---|---|---|
| **Build Order** | Write agent orchestration code first; add hosting/sandboxing infrastructure later. | Provision an isolated Linux sandbox first; layer agent tasks and skills on top. |
| **Out-of-the-Box** | Agent orchestration primitives (`Workflow`, `LlmAgent`, `RequestInput`). | Managed container with reasoning, planning, Bash terminal, and persistent file I/O. |
| **Top Priority** | Maximum runtime control and deploy-anywhere portability. | Security-first isolation limiting what code can touch and reach. |
| **Choose When** | You want full ownership of the runtime, custom hosting, and portability. | You want a pre-secured execution sandbox without operating container infrastructure yourself. |

---

## 3. Inside the Managed Sandbox & Security Boundary

### Compute & Preloaded Environment
Inside a Managed Agents sandbox, the agent gets an isolated Linux workspace designed for multi-step analysis:
- **Persistent filesystem:** Retains files, scripts, intermediate artifacts, and state across multi-turn interactions.
- **Bash terminal:** Lets the agent run shell commands and Python analysis scripts inside the container.
- **Preloaded toolchain:** Ships with **Python 3.11** (`pandas`, `numpy`, `google-genai`), **Node 20**, and standard CLI tools; runtime `pip` and `npm` installs persist inside the sandbox (when allowed by the network allowlist).

### The 6-Layer Security Boundary (Zero Ambient Credentials)
The core principle of the Managed Sandbox is **zero ambient credentials**: secrets are *never* placed into container environment variables where arbitrary generated Python code could read and exfiltrate them.

```mermaid
flowchart LR
    CALLER["Caller (IAM: aiplatform.user / admin)"] --> SBX["Managed Sandbox (Zero Ambient Creds, 7-day TTL, env_id)"]
    SBX -->|"Downscoped SA Read"| GCS["GCS Mount: cymbal-retail-analytics/sales/q3/northeast/"]
    SBX -->|"Network Allowlist + Scoped MCP Token"| MCP["MCP Endpoint: https://inventory.cymbal.internal/mcp"]
    SBX -.->|"Blocked (Default Deny)"| EXT["Undeclared External URLs / Other Buckets"]
```

| Layer | Security Responsibility |
|---|---|
| **1. Project IAM** | Separates who can *use* an agent (`roles/aiplatform.user` runs interactions) from who can *manage* it (`roles/aiplatform.admin` creates, updates, or deletes agents). |
| **2. Platform Service Account** | The authorized identity that reads mounted data on your behalf outside the untrusted sandbox process. |
| **3. Managed Sandbox** | Isolated execution & filesystem with **no ambient credentials** (`ambient_env` is empty). |
| **4. Network Allowlist** | **Closed by default** (`default_egress: deny`); governs all outbound traffic so undeclared URLs are blocked. |
| **5. External Systems (MCP) Egress** | Permits outbound calls only to allowlisted URLs, and injects backend MCP auth headers **only** when calling their matching configured MCP endpoint. |
| **6. Bucket & Skills Egress** | Attaches GCS and Skill Registry mounts using **downscoped tokens** restricted strictly to declared buckets and path prefixes (preventing reads of unrelated prefixes like `finance/payroll.csv`). |

### Lifecycle & Multi-Agent Collaboration
- **Orchestration Harness:** The managed sandbox runs on the **Antigravity** harness.
- **Rolling 7-Day TTL:** Every sandbox environment has a **7-day Time-To-Live**; every new interaction resets the 7-day timer.
- **Persistent Agent Configs:** Agent configurations stay active until an explicit `DELETE` call to the Agents API.
- **Multi-Agent Sharing via `env_id`:** Passing the same `env_id` lets multiple agents connect to the **same** sandbox filesystem and state—for example, Agent A writes intermediate sales findings and Agent B reads them to complete inventory reconciliation.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models both the declarative security perimeter and Cymbal Retail's Q3 umbrella diagnosis locally so you can inspect and test every boundary without cloud credentials:

1. **Declarative Policy ([`configs/sandbox-policy.json`](configs/sandbox-policy.json)):**
   - Pins `ttl_days: 7`, `ambient_credentials: false`, IAM roles (`roles/aiplatform.user` vs. `roles/aiplatform.admin`), `default_egress: "deny"` with a single allowlisted MCP URL, endpoint-scoped MCP token references, and downscoped read-only `gcs` / `skill_registry` mounts.
2. **Security Boundary & Lifecycle Engine ([`sandbox_boundary.py`](sandbox_boundary.py)):**
   - `authorize_iam()` enforces `user` (interact) vs. `admin` (create/update/delete) separation.
   - `EgressGuard` blocks undeclared URLs under default-deny egress and resolves/attaches `Authorization: Bearer ...` headers *only* for matching MCP endpoints.
   - `MountScopeGuard` enforces both bucket membership and `allowed_prefixes` before any read succeeds.
   - `SandboxEnvironment` and `SandboxPool` enforce `ambient_credentials=False`, reset the rolling 7-day `expires_at` timestamp via `touch()`, and share state by `env_id`.
3. **Hero Task Diagnosis ([`cymbal_analyzer.py`](cymbal_analyzer.py)):**
   - `run_cymbal_umbrella_diagnosis()` verifies IAM (`roles/aiplatform.user`), reads [`data/q3_umbrella_sales.json`](data/q3_umbrella_sales.json) through `MountScopeGuard`, finds the 5 worst-declining umbrella SKUs (`UMB-101` through `UMB-105`), queries [`data/live_inventory.json`](data/live_inventory.json) through `EgressGuard`, and runs `classify_decline_root_cause()` (`STOCK_PROBLEM`, `DEMAND_PROBLEM`, or `MIXED_PROBLEM`), writing `output/diagnosis.json` into the sandbox.
4. **1-to-1 Gherkin Verification ([`tests/test_sandbox_principles.py`](tests/test_sandbox_principles.py) & [`specs/cymbal-sandbox-agent.md`](specs/cymbal-sandbox-agent.md)):**
   - Maps 7 tests directly to the 6 Gherkin scenarios (zero ambient credentials + default-deny egress, endpoint-scoped MCP headers, downscoped GCS prefixes, IAM separation, shared `env_id` + 7-day TTL reset, Cymbal `STOCK_PROBLEM` diagnosis, and `DEMAND_PROBLEM` classification).

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and the local diagnosis demo:
- **Run all 7 boundary and hero-task tests:** `python -m unittest discover -s tests -v`
- **Run the Cymbal Retail diagnosis demo:** `python cymbal_analyzer.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When designing a new AI agent that executes code or touches sensitive company systems, apply this infrastructure-first checklist before writing analysis prompts:

1. **Choose your runtime model deliberately:** Pick **Code-First (ADK)** when you need full runtime portability and custom hosting, or **Infrastructure-First (Managed Agents API)** when isolated execution and managed security boundaries are the top priority.
2. **Write a declarative security policy first (`configs/sandbox-policy.json`):** Explicitly set `ambient_credentials: false` and `default_egress: "deny"` before adding a single endpoint or storage mount.
3. **Scope every credential to its smallest target:**
   - Bind MCP/API auth headers strictly to exact endpoint URLs (never expose secrets in container env vars).
   - Downscope storage mounts to the exact bucket and path prefix (`allowed_prefixes`) the task requires.
   - Separate end-user execution roles (`interact`) from lifecycle management roles (`create` / `update` / `delete`).
4. **Design multi-agent workflows around `env_id` & TTL:** Use a shared `env_id` when specialized agents collaborate on files, and remember that interactions reset the 7-day TTL while configs stay until deleted.
5. **Mirror boundaries in offline unit tests:** Build lightweight policy guards (`EgressGuard`, `MountScopeGuard`, `authorize_iam`) backed by Gherkin scenarios in `specs/` so every forbidden URL, unauthorized prefix, and role violation is verified offline in milliseconds before deploying.
