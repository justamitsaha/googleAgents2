# Defining the Agent, LROs, and `base_environment` Mounts

## Purpose of This Document

Creating an agent on the Control Plane looks simple on the surface—a single `client.agents.create(...)` call—but subtle cloud behaviors trip up real deployments: REST Long-Running Operations can finish `done=True` with an error, remote containers are not provisioned until the first interaction, and missing service-account permissions on mounted buckets surface only later as cryptic `"not found"` errors at runtime.

**The purpose of this document** is to explain *what* makes up a persistent agent definition, *how* SDK vs. REST LRO handling and CRUD lifecycles work, *why* `base_environment` provisions lazily and restricts source types to `gcs` and `skill`, and *how* to avoid the **P4SA bucket-permission gotcha**—all demonstrated offline in this folder's reference implementation.

### What This Document Covers
1. **Agent Definition Fields & CRUD Lifecycle**: Immutable `id` vs. mutable fields, plus the SDK vs. REST LRO error-checking rule.
2. **`base_environment` & Lazy Provisioning**: How `type: "remote"`, dev-vs-prod `network.allowlist` configs, and lazy container startup work.
3. **Mounting Cloud Storage & The P4SA Gotcha**: Why only `gcs` and `skill` sources are permitted and why missing P4SA permissions fail at runtime with `"not found"`.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`specs/agent-definition.md`](specs/agent-definition.md), [`agent_registry.py`](agent_registry.py), [`cymbal_agent_setup.py`](cymbal_agent_setup.py), `configs/`, and [`tests/test_defining_agent.py`](tests/test_defining_agent.py).
5. **Local Verification**: Running the offline tests and setup demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for defining agents and environment configs safely in new projects.

---

## 1. Agent Definition Fields, LROs & Lifecycle

When you define an agent on the Control Plane, it is stored as a **permanent cloud resource** independent of any single conversation run.

### Core Definition Fields
- **`id` (Immutable):** Unique resource identifier (e.g., `"cymbal-merch-analyst"`). Once created, `id` **cannot be renamed** because interaction history and permissions bind to it.
- **`base_agent`:** The foundation agent on the platform (e.g., `"antigravity-preview-05-2026"`).
- **`description`:** Optional human-readable summary of the agent's purpose.
- **`system_instruction`:** Persona, domain rules, and behavioral constraints.
- **`tools`:** Explicit list of tools the agent is permitted to call.
- **`base_environment`:** Runtime container type, mounted data/skill sources, and network egress allowlist.

```python
agent = client.agents.create(
    id="cymbal-merch-analyst",
    base_agent="antigravity-preview-05-2026",
    system_instruction="You are the Cymbal merchandising analyst...",
)
```

### SDK Auto-Polling vs. REST LRO Error Checking
- **Using the Python SDK:** `client.agents.create(...)` automatically polls the underlying Long-Running Operation (LRO) and returns the finished `AgentResource` (or raises if provisioning failed).
- **Using the REST API directly:** `create` returns an **operation handle**, not the agent. You must poll the operation until `done == True` **and then inspect `operation.error`**—an operation can finish `done == True` with an error payload instead of a created agent.

### Full CRUD Lifecycle
Because agent definitions are independent Control Plane resources, they support full lifecycle operations: `create`, `get`, `list`, `update` (all fields *except* `id`), and `delete`.

---

## 2. `base_environment` & Lazy Remote Provisioning

Every interaction run inherits the agent's `base_environment` unless explicitly overridden for that run:

```python
base_environment = {
    "type": "remote",                              # managed isolated Linux container
    "sources": [],                                 # GCS buckets or registry skills
    "network": {"allowlist": [{"domain": "*"}]},   # open for dev; tighten for prod
}
```

```mermaid
flowchart TD
    CREATE["agents.create(id, base_agent, system_instruction, base_environment)"] --> LRO["REST LRO (poll done=True & check error)"]
    LRO --> STORED["Agent stored on Control Plane (sandbox NOT provisioned yet)"]
    STORED --> INTERACT["First interaction runs -> Lazy provision remote Linux sandbox"]
    INTERACT --> P4SA{"P4SA has read access on gs://bucket?"}
    P4SA -->|"Yes"| MOUNT["Files appear under /.agent/data as ordinary files"]
    P4SA -->|"No"| ERR["Runtime read fails with 'not found'"]
```

- **Why `type: "remote"` provisions lazily:** Calling `agents.create` registers the configuration on the Control Plane without allocating a container. The remote Linux sandbox is provisioned **only when the first interaction runs**, keeping unused or rarely triggered agent definitions cheap to maintain.
- **Dev vs. Prod Network Hardening:** Outbound network traffic is closed by default unless allowlisted. During prototyping you can allow `{"domain": "*"}` (see [`configs/cymbal-agent-dev.json`](configs/cymbal-agent-dev.json)), then tighten the allowlist to exact internal hostnames like `{"domain": "inventory.cymbal.internal"}` before promoting to production (see [`configs/cymbal-agent-prod.json`](configs/cymbal-agent-prod.json)).

---

## 3. Data Mounts & The P4SA Permission Gotcha

### Permitted `sources` Types
Inside `base_environment.sources`, only **two** source types are valid:
1. **`gcs`** — a Google Cloud Storage bucket mounted into the sandbox filesystem.
2. **`skill`** — a Skill Registry skill mounted into the sandbox.

Each GCS mount uses three fields and conventionally mounts under `/.agent/data`, making cloud bucket objects appear as ordinary local files inside the sandbox:

```json
{"type": "gcs", "source": "gs://my-bucket", "target": "/.agent/data"}
```

### The P4SA Access Requirement (Common Failure Mode)
When the platform mounts a private Cloud Storage bucket into the sandbox, it reads objects using its **per-project service account (P4SA)**—**not** your personal developer credentials.

- **The Gotcha:** If P4SA does not have read permission (`Storage Object Viewer` or equivalent) on `gs://my-bucket`, **`agents.create` still succeeds** and the mount appears properly configured. Only later, when the agent runs an interaction and tries to read `/.agent/data/q3_sales.csv`, does the read fail with a `"not found"` error.
- **The Fix:** Grant the project's P4SA identity read access on the target bucket whenever you declare a `gcs` source mount.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the entire definition, LRO, lazy sandbox, and P4SA contract locally:

1. **Agent Registry & P4SA Simulator ([`agent_registry.py`](agent_registry.py)):**
   - `SourceMount` enforces `VALID_SOURCE_TYPES = {"gcs", "skill"}` (rejecting unsupported types such as `"s3"` with `ValueError`) and defaults `target` to `"/.agent/data"`.
   - `AgentPlatform` implements `create_rest()` (returns `RestOperation(done=False)`), `poll_operation()` (supports inspecting `op.error` when `done=True`), `create_sdk()` (auto-polls and raises `RuntimeError` on error), and `update()` (blocks changing `id` with `ValueError`).
   - `is_sandbox_provisioned()` stays `False` after `create_*` until `start_interaction()` lazily constructs `LazySandbox`.
   - `P4SABucketStore.read_as_p4sa()` raises `FileNotFoundError("not found: ...")` until `grant_p4sa_read()` is called—reproducing the exact runtime gotcha.
2. **Environment Configs ([`configs/cymbal-agent-dev.json`](configs/cymbal-agent-dev.json) & [`configs/cymbal-agent-prod.json`](configs/cymbal-agent-prod.json)):**
   - Demonstrate dev (`domain: "*"`, single GCS mount) vs. prod (`domain: "inventory.cymbal.internal"`, GCS + Skill Registry mounts).
3. **Runnable Demo ([`cymbal_agent_setup.py`](cymbal_agent_setup.py)):**
   - Loads `cymbal-agent-prod.json`, grants P4SA read access on `gs://cymbal-sales-prod`, creates the agent via `create_sdk()`, verifies `provisioned_before_first_interaction == False`, triggers `start_interaction()`, and reads `/.agent/data/q3_sales.csv`.
4. **1-to-1 Gherkin Verification ([`tests/test_defining_agent.py`](tests/test_defining_agent.py) & [`specs/agent-definition.md`](specs/agent-definition.md)):**
   - Tests REST LRO error checking, immutable `id` + CRUD lifecycle, lazy sandbox provisioning, `gcs`/`skill` source validation, P4SA missing-permission `"not found"` recovery, and dev/prod configs.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and setup demo:
- **Run all 6 tests:** `python -m unittest discover -s tests -v`
- **Run the setup & lazy-provisioning demo:** `python cymbal_agent_setup.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When defining managed agents in a brand-new project, adopt these five practices early:

1. **Maintain separate dev and prod config files (`configs/`):** Keep agent IDs, `base_agent` versions, mounts, and `network.allowlist` rules in JSON/YAML configs—prototype with `domain: "*"` in dev, and lock down exact domains in prod.
2. **Check `operation.error` on every REST LRO:** Never assume `done == True` means success; always assert `op.error is None` before treating the agent as ready.
3. **Treat `id` as a permanent contract:** Choose clear, stable kebab-case IDs (e.g., `cymbal-merch-analyst`) before creation since `id` is immutable across updates.
4. **Pair every `gcs` mount with a P4SA IAM check in your setup/IaC:** Automate granting P4SA read access on mounted buckets alongside agent deployment so you never hit runtime `"not found"` failures.
5. **Validate source types and mounts locally first:** Keep schema checks (`gcs`/`skill` only) and offline mount tests in your unit test suite before calling `agents.create` against a live project.
