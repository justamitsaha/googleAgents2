"""Demonstrates REST PATCH hardening, current-release allowlist constraint, and audit logging."""

from __future__ import annotations

import json
from dataclasses import asdict

from hardening_and_ops import (
    HardenedAgentService,
    InvalidArgumentError,
    SourceScopedReader,
    build_audit_record,
)


def run_hardening_demo() -> dict[str, object]:
    """Show current-release INVALID_ARGUMENT vs target domain allowlist and audit provenance."""
    sources = [{"type": "gcs", "source": "gs://cymbal-sales", "target": "/.agent/data"}]

    # 1. Current release: accepts {"domain": "*"}, rejects specific host with INVALID_ARGUMENT
    current_service = HardenedAgentService(allow_specific_domains=False)
    agent = current_service.create_agent(
        "cymbal-merch-analyst",
        {"type": "remote", "sources": sources, "network": {"allowlist": [{"domain": "*"}]}},
    ).result()

    try:
        current_service.patch_base_environment(
            agent.id,
            update_mask="base_environment",
            patch_body={
                "name": agent.id,
                "base_environment": {
                    "type": "remote",
                    "sources": sources,
                    "network": {"allowlist": [{"domain": "*.cymbal.example"}]},
                },
            },
        )
        current_release_error = None
    except InvalidArgumentError as exc:
        current_release_error = str(exc)

    # 2. Target prod mode: resending sources + tightened domain succeeds
    target_service = HardenedAgentService(allow_specific_domains=True)
    target_service.create_agent(
        "cymbal-merch-analyst",
        {"type": "remote", "sources": sources, "network": {"allowlist": [{"domain": "*"}]}},
    ).result()
    hardened = target_service.patch_base_environment(
        "cymbal-merch-analyst",
        update_mask="base_environment",
        patch_body={
            "name": "cymbal-merch-analyst",
            "base_environment": {
                "type": "remote",
                "sources": sources,
                "network": {"allowlist": [{"domain": "*.cymbal.example"}]},
            },
        },
    )

    # 3. Per-source token read & defensive audit record
    reader = SourceScopedReader(
        mounted_sources=hardened.base_environment["sources"],
        backing_data={"gs://cymbal-sales": {"q3.csv": "UMB-101,-40"}},
    )
    _csv, scoped_token = reader.read("gs://cymbal-sales", "q3.csv")

    audit = build_audit_record(
        run_id="run-prod-001",
        steps=[
            {"type": "function_result", "tool": "filesystem_read", "observation": "UMB-101: -40%"},
            {"type": "function_result", "tool": "inventory_mcp", "observation": "UMB-101: 0 on_hand"},
            {"type": "model_output", "text": "Stock problem confirmed on UMB-101."},
        ],
        usage={"input_tokens": 1100, "output_tokens": 180, "thought_tokens": 520},
        latency_ms=2340,
    )

    return {
        "current_release_error": current_release_error,
        "hardened_allowlist": hardened.base_environment["network"]["allowlist"],
        "preserved_sources_count": len(hardened.base_environment["sources"]),
        "scoped_token_used": scoped_token,
        "audit_record": asdict(audit),
    }


if __name__ == "__main__":
    print(json.dumps(run_hardening_demo(), indent=2))
