# Code Execution: Sandboxes and the Gemini SDK

## Purpose of This Document

When an agent writes data-analysis code incrementally—loading a CSV in step 1, filtering anomalies in step 2, and generating a chart in step 3—re-provisioning a fresh stateless container on every turn wastes time and forces the agent to reload data from scratch. At the same time, calling the Gemini Sandbox SDK requires knowing how `execute_code` stages files, how TTL resets work, and how binary `Chunk` outputs are decoded.

**The purpose of this document** is to explain the **stateful Code Execution sandbox lifecycle** (`Create` → `Execute` → `Delete` / `TTL`), the **five `client.agent_engines.sandboxes` operations**, the **machine configurations and fixed library stack**, and how to parse **`Chunk` outputs** cleanly—demonstrated offline in this folder.

### What This Document Covers
1. **Sandbox Lifecycle & State Isolation**: Fast creation (`< 1s`), in-memory persistence across `execute_code` calls, 14-day TTL resets, and `force=True` cascade deletion.
2. **Machine Configurations & Fixed Libraries**: Choosing `2 vCPU / 1.5 GB` vs. `4 vCPU / 4 GB` and working within the 125+ pre-installed packages.
3. **The Five SDK Operations & Parsing `Chunk` Outputs**: Staging `bytes` files, capturing `msg_out`/`msg_err`, and decoding `bytes`-encoded `file_name` attributes.
4. **End-to-End Walkthrough of the Reference Implementation**: Connecting [`gemini_sandbox_sdk.py`](gemini_sandbox_sdk.py), [`incremental_analysis_demo.py`](incremental_analysis_demo.py), and [`tests/test_gemini_sandbox_sdk.py`](tests/test_gemini_sandbox_sdk.py).
5. **Local Verification**: Running the offline tests and incremental analysis demo.
6. **Applying These Principles From Scratch in Any New Project**: A practical checklist for integrating the Gemini Sandbox SDK reliably.

---

## 1. Sandbox Lifecycle, State Persistence & Isolation

```mermaid
sequenceDiagram
    participant App as Caller SDK
    participant SBX as client.agent_engines.sandboxes

    App->>SBX: create(name=engine, config=display_name, spec=code_execution_environment)
    SBX-->>App: sandbox_resource_name
    App->>SBX: execute_code(files=[{"name": "sales.csv", "content": bytes}], code="load rows")
    SBX-->>App: Chunk(application/json -> msg_out), state keeps `rows`
    App->>SBX: execute_code(code="compute stats on rows + write report.svg")
    SBX-->>App: Chunk(msg_out) + Chunk(image/svg+xml, metadata.attributes["file_name"]=b"report.svg")
    App->>SBX: delete(name=sandbox_resource_name)
```

### Three Lifecycle Stages
1. **Create (`< 1s`):** Provisioned under a parent **Agent Engine** (`agent_engine.api_resource.name`); pass `display_name` in `config` and `code_execution_environment` in `spec`.
2. **Execute (`execute_code`):** Runs Python (or JavaScript) and returns structured outputs. Execution is **stateful across calls**—variables, imports, and loaded DataFrames stay resident in memory so subsequent `execute_code` calls can compute directly on earlier results.
3. **Delete / TTL:** Sandboxes support a configurable TTL up to **14 days**, and **every `execute_code` call resets the TTL timer**. Call `delete` explicitly to release resources immediately, or delete the parent Agent Engine with **`force=True`** to cascade-delete all owned sandboxes (deleting with `force=False` fails while active sandboxes remain).

### State Isolation Rule
State is scoped strictly to one `sandbox_resource_name`. Two separate sandboxes share **zero** memory or files; provisioning a second sandbox starts completely blank.

---

## 2. Machine Configurations & Fixed Libraries

- **Compute options:** Default `2 vCPU, 1.5 GB RAM` (`MACHINE_CONFIG_DEFAULT_VCPU2_RAM1_5GIB`), or large **`MACHINE_CONFIG_VCPU4_RAM4GIB`** (`4 vCPU, 4 GB RAM`) for heavier analytical payloads.
- **Pre-installed libraries (125+ fixed packages; no `pip install`, no network):**
  - Core numerical: **NumPy `2.1.3`**, **Pandas `2.2.3`**, **SciPy `1.15.2`**
  - Machine learning: **scikit-learn `1.6.1`**, **XGBoost `3.2.0`**
  - Visualization & documents: **Matplotlib `3.10.1`**, **Plotly `6.1.2`**, **Seaborn `0.13.2`**, **`openpyxl`**, **`PyPDF2`**

---

## 3. Five SDK Operations & Parsing `response.outputs`

### `client.agent_engines.sandboxes` Surface

| Operation | Purpose |
|---|---|
| **`create`** | Provision a sandbox under `agent_engine.api_resource.name`; returns `sandbox_operation.response.name`. |
| **`execute_code`** | Run `input_data={"code": ..., "files": [{"name": ..., "content": bytes}]}` (writes staged `bytes` files to the working directory before executing code). |
| **`get`** | Fetch metadata for a single sandbox by its full resource name. |
| **`list`** | List all active sandboxes owned by an Agent Engine. |
| **`delete`** | Immediately delete a sandbox by resource name. |

### Parsing `Chunk` Objects in `response.outputs`
`execute_code` returns a list of `Chunk` items that mix text streams and generated binary artifacts:
- **Stdout / stderr:** When `mime_type == "application/json"` and `metadata is None`, decode `output.data` as UTF-8 JSON and read **`msg_out`** and **`msg_err`**.
- **Generated files (e.g., PNGs, SVGs, CSVs):** Look in `output.metadata.attributes["file_name"]`—**decode it from `bytes` if needed!**—and read the raw artifact bytes from `output.data`.

---

## 4. End-to-End Walkthrough of the Reference Implementation

This lesson folder models the full SDK surface, stateful namespace, and `Chunk` decoder offline:

1. **SDK Facade & Sandbox Engine ([`gemini_sandbox_sdk.py`](gemini_sandbox_sdk.py)):**
   - `AgentEnginesNamespace` supports `create()` and `delete(name, force=...)`, raising `RuntimeError` on `force=False` when sandboxes exist and cascading deletes when `force=True`.
   - `SandboxesNamespace` implements `create`, `get`, `list`, `delete`, and `execute_code`: validates `VALID_LANGUAGES` and `VALID_MACHINE_CONFIGS`, resets `expires_at` (`+14` days) on every `execute_code`, persists each sandbox's Python `namespace` and `files` across calls, and emits `Chunk` objects for JSON `msg_out`/`msg_err` plus newly created files with `bytes`-encoded `file_name` metadata.
   - `parse_sandbox_outputs()` decodes `msg_out`/`msg_err` and UTF-8 `file_name` attributes into clean `stdout`, `stderr`, and `files` dictionaries.
2. **Incremental Analysis Demo ([`incremental_analysis_demo.py`](incremental_analysis_demo.py)):**
   - Creates a `MACHINE_CONFIG_VCPU4_RAM4GIB` sandbox, loads `sales.csv` (`bytes`) into `rows` in Step 1, computes total revenue from in-memory `rows` + writes `summary.svg` in Step 2, parses `Chunk` outputs, and deletes the sandbox.
3. **1-to-1 Gherkin Verification ([`tests/test_gemini_sandbox_sdk.py`](tests/test_gemini_sandbox_sdk.py) & [`specs/sandbox-sdk.md`](specs/sandbox-sdk.md)):**
   - Validates cross-call variable persistence + cross-sandbox isolation, 14-day TTL reset + `force=True` cascade delete, `Chunk` JSON/`bytes` filename parsing, and CRUD + `machine_config` validation.

---

## 5. Local Verification

From this lesson directory, run the offline unit tests and incremental analysis demo:
- **Run all 5 tests:** `python -m unittest discover -s tests -v`
- **Run the incremental sandbox demo:** `python incremental_analysis_demo.py`

---

## 6. Applying These Principles From Scratch in Any New Project

When integrating Gemini Code Execution sandboxes into any new application:

1. **Reuse one sandbox across related analytical turns:** Create the sandbox once per session/task so intermediate DataFrames stay in memory across `execute_code` calls, and clean it up explicitly with `delete()` (or `force=True` on engine teardown) when finished.
2. **Always stage `input_data["files"]` as `bytes`:** Encode CSV/JSON inputs to UTF-8 `bytes` before calling `execute_code`.
3. **Write one defensive `Chunk` parser helper:** Always check `mime_type == "application/json"` with `metadata is None` for `msg_out`/`msg_err`, and handle both `bytes` and `str` for `metadata.attributes["file_name"]`.
4. **Right-size `machine_config` upfront:** Use default `2 vCPU / 1.5 GB` for lightweight scripts and switch to `MACHINE_CONFIG_VCPU4_RAM4GIB` for larger Pandas/NumPy/scikit-learn workloads.
5. **Verify incremental state and cleanup offline:** Test multi-step variable retention, TTL refresh, and `force=True` deletion using unit tests before running against live Agent Engine quotas.
