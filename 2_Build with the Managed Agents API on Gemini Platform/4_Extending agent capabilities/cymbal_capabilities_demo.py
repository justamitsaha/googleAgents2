"""End-to-end demonstration of packaging/mounting a skill and configuring all 3 tool kinds."""

from __future__ import annotations

import json
from pathlib import Path

from capabilities_registry import (
    RegionalSkillRegistry,
    package_skill_dir,
    run_local_function_turn,
    run_opt_in_search,
    validate_tools_config,
)

BASE_DIR = Path(__file__).resolve().parent


def assemble_cymbal_capabilities() -> dict[str, object]:
    """Package the retail skill, publish to us-central1, validate tools, and run sample calls."""
    # 1. Package & publish skill via regional LRO
    pkg = package_skill_dir(BASE_DIR / "skills" / "retail-decline-diagnosis")
    registry = RegionalSkillRegistry(project="cymbal-prod", region="us-central1")
    op = registry.create_skill(pkg, polls_required=1)
    while not op.done:
        op = registry.poll_operation(op.operation_id)
    assert op.result is not None

    # 2. Validate durable tools (no MCP auth tokens in durable definition)
    durable_tools = validate_tools_config(
        [
            {"type": "code_execution"},
            {"type": "filesystem"},
            {"type": "google_search"},
            {"type": "mcp_server", "name": "inventory", "url": "https://mcp.cymbal.internal/inventory"},
            {"type": "local_function", "name": "fetch_margin_override"},
        ]
    )

    # 3. Runtime-only MCP token + opt-in search annotations + local host-process function
    runtime_mcp_auth = {"inventory": {"Authorization": "Bearer fresh-ephemeral-token"}}
    search_output = run_opt_in_search("Northeast Q3 umbrella weather", durable_tools)
    local_turn = run_local_function_turn(
        {"name": "fetch_margin_override", "args": {"sku": "UMB-101"}},
        local_registry={"fetch_margin_override": lambda sku: {"sku": sku, "margin_tier": "CORE"}},
    )

    # 4. Pin skill version in prod mount
    mounted_files = registry.resolve_mount(op.result.resource_path, target="/.agent/skills")
    return {
        "published_skill_version": op.result.resource_path,
        "mounted_skill_paths": sorted(mounted_files.keys()),
        "durable_tool_count": len(durable_tools),
        "runtime_mcp_token_attached": "inventory" in runtime_mcp_auth,
        "search_annotations_count": len(search_output["annotations"]),
        "local_function_response": local_turn["tool_response"],
    }


if __name__ == "__main__":
    print(json.dumps(assemble_cymbal_capabilities(), indent=2))
