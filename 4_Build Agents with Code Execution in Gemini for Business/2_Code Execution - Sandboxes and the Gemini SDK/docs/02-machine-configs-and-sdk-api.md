# Machine Configs, Pre-installed Libraries & Gemini SDK

## Machine Configurations & Fixed Library Set
- **Compute options**: Default `2 vCPU, 1.5 GB RAM`; large `MACHINE_CONFIG_VCPU4_RAM4GIB` (`4 vCPU, 4 GB RAM`).
- **Pre-installed packages (125+ fixed; no `pip install`, no network)**:
  - NumPy `2.1.3`, Pandas `2.2.3`, SciPy `1.15.2`
  - scikit-learn `1.6.1`, XGBoost `3.2.0`
  - Matplotlib `3.10.1`, Plotly `6.1.2`, Seaborn `0.13.2`
  - `openpyxl`, `PyPDF2`

## Five SDK Operations (`client.agent_engines.sandboxes`)
| Operation | Purpose |
|---|---|
| `create` | Provision sandbox under `agent_engine.api_resource.name`; returns `sandbox_operation.response.name` |
| `execute_code` | Run `input_data={"code": ..., "files": [{"name": ..., "content": bytes}]}` (writes files to working dir first) |
| `get` | Fetch a single sandbox by resource name |
| `list` | List all sandboxes under an Agent Engine |
| `delete` | Immediately delete a sandbox |

## Parsing `response.outputs` (`Chunk` Objects)
- **Stdout / stderr**: `mime_type == "application/json"` and `metadata is None` → decode `output.data` UTF-8 JSON for `msg_out` and `msg_err`.
- **Generated files (e.g., PNG charts)**: `output.metadata.attributes["file_name"]` (decode if `bytes`!) with raw file bytes in `output.data`.
