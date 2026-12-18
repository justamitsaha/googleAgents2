# Gemini Code Execution Sandbox SDK Specification

## 1. Background
- **Purpose**: Faithfully model `client.agent_engines.sandboxes` (`create`, `execute_code`, `get`, `list`, `delete`), stateful variable/filesystem persistence across incremental `execute_code` calls, 14-day TTL resets, `force=True` cascade delete on parent `AgentEngine`, machine configurations, and `Chunk` response parsing (`msg_out`/`msg_err` + `bytes` `file_name` decoding).

## 2. Incremental Analysis Sequence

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

## 3. Pinned Versions
| Component / Library | Pinned Version / Config | Notes |
|---|---|---|
| Python | `>=3.11` | SDK facade & stateful sandbox runtime |
| `MAX_TTL_DAYS` | `14` | Reset on every `execute_code` call |
| Machine Configs | `MACHINE_CONFIG_DEFAULT_VCPU2_RAM1_5GIB` / `MACHINE_CONFIG_VCPU4_RAM4GIB` | `2 vCPU / 1.5 GB` default vs. `4 vCPU / 4 GB` large |
| Pre-installed Sandbox Libs | NumPy `2.1.3`, Pandas `2.2.3`, SciPy `1.15.2`, scikit-learn `1.6.1`, XGBoost `3.2.0`, Matplotlib `3.10.1`, Plotly `6.1.2`, Seaborn `0.13.2`, `openpyxl`, `PyPDF2` | Fixed 125+ package set (no `pip install`) |

## 4. Technical Design

### SDK Operations & Output Parsing (`gemini_sandbox_sdk.py`)
1. **`AgentEnginesNamespace` (`client.agent_engines`):**
   - `create()` provisions the parent Agent Engine resource (`api_resource.name`).
   - `delete(name, force=False)` rejects deletion with `RuntimeError` while sandboxes remain unless `force=True` cascade-deletes all owned sandboxes.
2. **`SandboxesNamespace` (`client.agent_engines.sandboxes`):**
   - `create(name, config, spec)` validates `VALID_LANGUAGES` and `VALID_MACHINE_CONFIGS`, returning `SandboxOperation` (`.response.name`).
   - `execute_code(name, input_data)` refreshes the 14-day TTL, stages `input_data["files"]` (`bytes`) into the working directory, executes code against the sandbox's persistent `namespace` + filesystem, and returns `ExecuteCodeResponse(outputs=[Chunk(...)])`.
   - `get`, `list`, and `delete` provide resource inspection and immediate cleanup.
3. **`parse_sandbox_outputs(outputs)`:**
   - Decodes `mime_type == "application/json"` (`metadata is None`) chunks into `stdout` (`msg_out`) and `stderr` (`msg_err`).
   - Extracts generated artifact chunks via `metadata.attributes["file_name"]` (UTF-8 decoding if `bytes`) paired with raw file bytes.

## 5. Gherkin Scenarios

```gherkin
Feature: Stateful Sandboxes and Gemini SDK Operations

  Scenario: Variables and staged files persist across execute_code calls in one sandbox
    Given a created sandbox "data_sandbox"
    When Call 1 stages "sales.csv" and assigns `rows` in memory
    And Call 2 computes metrics using `rows` without reloading the file
    Then Call 2 succeeds using the in-memory `rows` variable
    And a second sandbox has no access to `rows`

  Scenario: execute_code resets the 14-day TTL and AgentEngine delete(force=True) cascades
    Given an AgentEngine owning an active sandbox created at day 0
    When execute_code runs at day 10
    Then the sandbox expires_at shifts to day 24
    And deleting the AgentEngine with force=False fails while sandboxes exist
    And deleting with force=True removes both the engine and all its sandboxes

  Scenario: Chunk parser decodes stdout/stderr JSON and bytes-encoded file_name metadata
    Given response.outputs containing an application/json chunk and a file chunk with bytes file_name
    When parse_sandbox_outputs processes the chunks
    Then stdout/stderr are extracted from msg_out/msg_err
    And the generated file is keyed by its UTF-8 decoded string filename with raw bytes intact

  Scenario: SDK supports create, get, list, delete and validates machine configs
    Given an AgentEngine with default or MACHINE_CONFIG_VCPU4_RAM4GIB sandbox spec
    When calling create, get, list, and delete on client.agent_engines.sandboxes
    Then list reflects active sandboxes, get fetches by name, and delete removes immediately
```
