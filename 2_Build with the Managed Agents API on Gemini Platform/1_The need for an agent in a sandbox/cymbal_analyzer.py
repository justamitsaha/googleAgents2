"""Cymbal Retail hero task running inside the Managed Sandbox security boundary."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sandbox_boundary import (
    EgressGuard,
    MountScopeGuard,
    SandboxEnvironment,
    SandboxPolicy,
    SandboxPool,
    authorize_iam,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_POLICY_PATH = BASE_DIR / "configs" / "sandbox-policy.json"
SALES_BUCKET = "cymbal-retail-analytics"
SALES_OBJECT = "sales/q3/northeast/q3_umbrella_sales.json"
INVENTORY_MCP_URL = "https://inventory.cymbal.internal/mcp"


def classify_decline_root_cause(
    worst_products: list[dict[str, Any]],
    inventory_by_sku: dict[str, dict[str, Any]],
) -> str:
    """Classify decline as STOCK_PROBLEM, DEMAND_PROBLEM, or MIXED_PROBLEM."""
    if not worst_products:
        return "UNKNOWN"

    constrained = 0
    for item in worst_products:
        stock = inventory_by_sku.get(item["sku"], {})
        if stock.get("stock_status") in {"OUT_OF_STOCK", "CRITICAL_LOW"}:
            constrained += 1

    if constrained == len(worst_products):
        return "STOCK_PROBLEM"
    if constrained == 0:
        return "DEMAND_PROBLEM"
    return "MIXED_PROBLEM"


def run_cymbal_umbrella_diagnosis(
    env: SandboxEnvironment,
    caller_role: str,
    egress: EgressGuard,
    mounts: MountScopeGuard,
    gcs_reader: Any,
    mcp_transport: Any,
) -> dict[str, Any]:
    """Execute Cymbal Retail's Q3 Northeast umbrella diagnosis inside the sandbox boundary."""
    authorize_iam(env.policy, caller_role, "interact")
    env.touch()

    sales_raw = mounts.read(SALES_BUCKET, SALES_OBJECT, gcs_reader)
    sales_data = json.loads(sales_raw)

    worst_five = sorted(sales_data["products"], key=lambda p: p["change_pct"])[:5]
    inventory_payload = egress.request(INVENTORY_MCP_URL, mcp_transport)
    inventory_by_sku = inventory_payload["inventory"]

    enriched_top5 = [
        {
            **product,
            "on_hand": inventory_by_sku.get(product["sku"], {}).get("on_hand"),
            "stock_status": inventory_by_sku.get(product["sku"], {}).get("stock_status"),
        }
        for product in worst_five
    ]
    classification = classify_decline_root_cause(worst_five, inventory_by_sku)

    diagnosis = {
        "region": sales_data["region"],
        "quarter": sales_data["quarter"],
        "overall_yoy_change_pct": sales_data["overall_yoy_change_pct"],
        "worst_five_products": enriched_top5,
        "classification": classification,
    }
    env.write_file("output/diagnosis.json", json.dumps(diagnosis, indent=2))
    return diagnosis


if __name__ == "__main__":
    policy = SandboxPolicy.from_file(DEFAULT_POLICY_PATH)
    pool = SandboxPool(policy)
    sandbox = pool.get_or_create("cymbal-q3-env")

    local_sales = (BASE_DIR / "data" / "q3_umbrella_sales.json").read_text(encoding="utf-8")
    local_inventory = json.loads((BASE_DIR / "data" / "live_inventory.json").read_text(encoding="utf-8"))

    egress_guard = EgressGuard(policy, secret_resolver=lambda ref: f"resolved:{ref}")
    mount_guard = MountScopeGuard(policy)

    result = run_cymbal_umbrella_diagnosis(
        env=sandbox,
        caller_role="roles/aiplatform.user",
        egress=egress_guard,
        mounts=mount_guard,
        gcs_reader=lambda _bucket, _path: local_sales,
        mcp_transport=lambda _url, _headers: local_inventory,
    )
    print(json.dumps(result, indent=2))
