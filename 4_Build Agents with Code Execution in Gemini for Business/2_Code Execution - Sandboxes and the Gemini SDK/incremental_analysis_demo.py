"""Incremental multi-step sandbox analysis demo using the Gemini Sandbox SDK model."""

from __future__ import annotations

import json

from gemini_sandbox_sdk import (
    CreateAgentEngineSandboxConfig,
    GeminiSdkClient,
    parse_sandbox_outputs,
)


def run_incremental_demo() -> dict[str, object]:
    client = GeminiSdkClient()
    agent_engine = client.agent_engines.create(project="cymbal-analytics", location="us-central1")

    # 1. Create stateful sandbox with 4 vCPU / 4 GiB machine config
    sbx_op = client.agent_engines.sandboxes.create(
        name=agent_engine.api_resource.name,
        config=CreateAgentEngineSandboxConfig(display_name="data_sandbox"),
        spec={
            "code_execution_environment": {
                "code_language": "LANGUAGE_PYTHON",
                "machine_config": "MACHINE_CONFIG_VCPU4_RAM4GIB",
            }
        },
    )
    sbx_name = sbx_op.response.name

    # 2. Step 1: stage sales.csv bytes and load into `rows` in memory
    csv_bytes = b"sku,revenue_usd\nUMB-101,1200\nUMB-102,850\nUMB-103,640\n"
    step1 = client.agent_engines.sandboxes.execute_code(
        name=sbx_name,
        input_data={
            "code": "import csv\nwith open('sales.csv', 'r') as f:\n    rows = list(csv.DictReader(f))\nprint(f'Loaded {len(rows)} rows')",
            "files": [{"name": "sales.csv", "content": csv_bytes}],
        },
    )

    # 3. Step 2: compute metrics using `rows` still in memory + write output artifact
    step2 = client.agent_engines.sandboxes.execute_code(
        name=sbx_name,
        input_data={
            "code": (
                "total = sum(int(r['revenue_usd']) for r in rows)\n"
                "print(f'Total revenue: ${total}')\n"
                "with open('summary.svg', 'w') as out:\n"
                "    out.write(f'<svg><text>Total={total}</text></svg>')\n"
            )
        },
    )

    parsed1 = parse_sandbox_outputs(step1.outputs)
    parsed2 = parse_sandbox_outputs(step2.outputs)

    # 4. Clean up sandbox explicitly
    client.agent_engines.sandboxes.delete(name=sbx_name)
    remaining = client.agent_engines.sandboxes.list(name=agent_engine.api_resource.name)

    return {
        "sandbox_name": sbx_name,
        "step1_stdout": parsed1["stdout"],
        "step2_stdout": parsed2["stdout"],
        "generated_files": {k: v.decode("utf-8") for k, v in parsed2["files"].items()},
        "remaining_sandboxes_after_delete": len(remaining),
    }


if __name__ == "__main__":
    print(json.dumps(run_incremental_demo(), indent=2))
