"""Unit tests mapped to specs/sandbox-sdk.md."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone

from gemini_sandbox_sdk import (
    Chunk,
    ChunkMetadata,
    CreateAgentEngineSandboxConfig,
    GeminiSdkClient,
    parse_sandbox_outputs,
)
from incremental_analysis_demo import run_incremental_demo


class GeminiSandboxSdkTests(unittest.TestCase):
    """Validates stateful sandboxes, TTL reset, force=True cascade, chunks, and lifecycle CRUD."""

    def setUp(self) -> None:
        self.client = GeminiSdkClient()
        self.engine = self.client.agent_engines.create()
        self.engine_name = self.engine.api_resource.name

    def test_scenario_stateful_variables_persist_across_calls_and_isolate_across_sandboxes(self) -> None:
        sbx1 = self.client.agent_engines.sandboxes.create(
            name=self.engine_name,
            config=CreateAgentEngineSandboxConfig("s1"),
            spec={"code_execution_environment": {}},
        ).response.name
        sbx2 = self.client.agent_engines.sandboxes.create(
            name=self.engine_name,
            config=CreateAgentEngineSandboxConfig("s2"),
            spec={"code_execution_environment": {}},
        ).response.name

        self.client.agent_engines.sandboxes.execute_code(
            name=sbx1,
            input_data={
                "code": "import csv\nwith open('data.csv') as f:\n    rows = list(csv.DictReader(f))",
                "files": [{"name": "data.csv", "content": b"a,b\n1,2\n"}],
            },
        )
        res2 = self.client.agent_engines.sandboxes.execute_code(
            name=sbx1,
            input_data={"code": "print(len(rows), rows[0]['b'])"},
        )
        self.assertEqual(parse_sandbox_outputs(res2.outputs)["stdout"], "1 2")

        # Separate sandbox starts completely fresh with no `rows`
        isolated = self.client.agent_engines.sandboxes.execute_code(
            name=sbx2,
            input_data={"code": "print(rows)"},
        )
        self.assertIn("NameError", parse_sandbox_outputs(isolated.outputs)["stderr"])

    def test_scenario_ttl_resets_on_execute_and_force_delete_cascades(self) -> None:
        t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        sbx = self.client.agent_engines.sandboxes.create(
            name=self.engine_name,
            config=CreateAgentEngineSandboxConfig("ttl-test"),
            spec={"code_execution_environment": {}},
            now=t0,
        ).response.name

        t10 = t0 + timedelta(days=10)
        self.client.agent_engines.sandboxes.execute_code(
            name=sbx,
            input_data={"code": "x = 1"},
            now=t10,
        )
        info = self.client.agent_engines.sandboxes.get(name=sbx)
        self.assertEqual(info.expires_at, t10 + timedelta(days=14))

        with self.assertRaises(RuntimeError):
            self.client.agent_engines.delete(name=self.engine_name, force=False)

        self.client.agent_engines.delete(name=self.engine_name, force=True)
        with self.assertRaises(KeyError):
            self.client.agent_engines.sandboxes.get(name=sbx)

    def test_scenario_chunk_parser_handles_json_and_bytes_file_name(self) -> None:
        outputs = [
            Chunk(
                data=json.dumps({"msg_out": "hello stdout", "msg_err": ""}).encode("utf-8"),
                mime_type="application/json",
                metadata=None,
            ),
            Chunk(
                data=b"\x89PNG_BYTES",
                mime_type="image/png",
                metadata=ChunkMetadata(attributes={"file_name": b"chart.png"}),
            ),
        ]
        parsed = parse_sandbox_outputs(outputs)
        self.assertEqual(parsed["stdout"], "hello stdout")
        self.assertEqual(parsed["stderr"], "")
        self.assertEqual(parsed["files"], {"chart.png": b"\x89PNG_BYTES"})

    def test_scenario_crud_operations_and_machine_config_validation(self) -> None:
        with self.assertRaises(ValueError):
            self.client.agent_engines.sandboxes.create(
                name=self.engine_name,
                config=CreateAgentEngineSandboxConfig("bad"),
                spec={"code_execution_environment": {"machine_config": "VCPU64_INVALID"}},
            )

        op = self.client.agent_engines.sandboxes.create(
            name=self.engine_name,
            config=CreateAgentEngineSandboxConfig("data_sandbox"),
            spec={
                "code_execution_environment": {
                    "code_language": "LANGUAGE_PYTHON",
                    "machine_config": "MACHINE_CONFIG_VCPU4_RAM4GIB",
                }
            },
        )
        sbx_name = op.response.name
        self.assertEqual(len(self.client.agent_engines.sandboxes.list(name=self.engine_name)), 1)
        self.assertEqual(self.client.agent_engines.sandboxes.get(name=sbx_name).machine_config, "MACHINE_CONFIG_VCPU4_RAM4GIB")

        self.client.agent_engines.sandboxes.delete(name=sbx_name)
        self.assertEqual(self.client.agent_engines.sandboxes.list(name=self.engine_name), [])

    def test_demo_runs_cleanly(self) -> None:
        out = run_incremental_demo()
        self.assertEqual(out["step1_stdout"], "Loaded 3 rows")
        self.assertEqual(out["step2_stdout"], "Total revenue: $2690")
        self.assertIn("summary.svg", out["generated_files"])
        self.assertEqual(out["remaining_sandboxes_after_delete"], 0)


if __name__ == "__main__":
    unittest.main()
