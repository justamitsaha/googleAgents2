"""Demonstrates defining cymbal-merch-analyst via SDK & REST LROs with P4SA GCS mounting."""

from __future__ import annotations

import json
from pathlib import Path

from agent_registry import AgentPlatform, P4SABucketStore

BASE_DIR = Path(__file__).resolve().parent


def run_setup_demo() -> dict[str, object]:
    """Load prod config, demonstrate lazy provisioning, P4SA mount access, and CRUD."""
    config = json.loads((BASE_DIR / "configs" / "cymbal-agent-prod.json").read_text(encoding="utf-8"))

    store = P4SABucketStore(service_account_email="service-123456@gcp-sa-aiplatform.iam.gserviceaccount.com")
    store.put_object("gs://cymbal-sales-prod", "q3_sales.csv", "sku,change_pct\nUMB-101,-40\n")
    store.grant_p4sa_read("gs://cymbal-sales-prod")

    platform = AgentPlatform(bucket_store=store)
    agent = platform.create_sdk(
        id=config["id"],
        base_agent=config["base_agent"],
        description=config["description"],
        system_instruction=config["system_instruction"],
        tools=config["tools"],
        base_environment=config["base_environment"],
    )

    provisioned_before_run = platform.is_sandbox_provisioned(agent.id)
    sandbox = platform.start_interaction(agent.id)
    provisioned_after_run = platform.is_sandbox_provisioned(agent.id)
    mounted_csv = sandbox.read_file("/.agent/data/q3_sales.csv")

    return {
        "agent_id": agent.id,
        "base_agent": agent.base_agent,
        "provisioned_before_first_interaction": provisioned_before_run,
        "provisioned_after_first_interaction": provisioned_after_run,
        "mounted_file_preview": mounted_csv.strip(),
    }


if __name__ == "__main__":
    print(json.dumps(run_setup_demo(), indent=2))
