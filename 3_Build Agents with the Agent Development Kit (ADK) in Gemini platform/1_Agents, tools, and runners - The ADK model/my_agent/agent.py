"""Customer-support billing specialist agent exposing module-level `root_agent`."""

from __future__ import annotations

from typing import Any

try:
    from google.adk import Agent  # type: ignore[import-not-found]
except ImportError:
    from adk_core import Agent

_BILLING_DB: dict[str, dict[str, Any]] = {
    "ACC-100": {
        "account_id": "ACC-100",
        "customer": "Acme Corp",
        "balance_usd": 420.50,
        "status": "PAST_DUE",
        "invoices": [
            {"invoice_id": "INV-901", "amount_usd": 420.50, "status": "UNPAID"},
            {"invoice_id": "INV-842", "amount_usd": 199.00, "status": "PAID"},
        ],
    },
    "ACC-200": {
        "account_id": "ACC-200",
        "customer": "Northwind LLC",
        "balance_usd": 0.00,
        "status": "CURRENT",
        "invoices": [
            {"invoice_id": "INV-910", "amount_usd": 150.00, "status": "PAID"},
        ],
    },
}


def lookup_account(account_id: str) -> dict[str, Any]:
    """Retrieves the current balance and status for a given billing account.

    Args:
        account_id: The unique identifier for the customer account.

    Returns:
        dict: The account details, or an error status if not found.
    """
    record = _BILLING_DB.get(account_id)
    if not record:
        return {"status": "NOT_FOUND", "account_id": account_id}
    return {
        "status": record["status"],
        "account_id": record["account_id"],
        "customer": record["customer"],
        "balance_usd": record["balance_usd"],
    }


def list_invoices(account_id: str) -> dict[str, Any]:
    """Lists recent invoices and payment statuses for a given billing account.

    Args:
        account_id: The unique identifier for the customer account.

    Returns:
        dict: List of invoices for the account, or an empty list if unknown.
    """
    record = _BILLING_DB.get(account_id)
    if not record:
        return {"account_id": account_id, "invoices": []}
    return {"account_id": account_id, "invoices": record["invoices"]}


billing_agent = Agent(
    name="billing_agent",
    model="gemini-flash-latest",
    description="Answers billing and payment questions.",
    instruction=(
        "You are a billing specialist. Answer questions about account balances, "
        "payment history, and invoices using lookup_account and list_invoices. "
        "Do not handle shipping returns or non-billing inquiries."
    ),
    tools=[lookup_account, list_invoices],
    output_key="billing_response",
)

# Mandatory module-level entry point discovered by `adk run`, `adk web`, and `adk api_server`.
root_agent = billing_agent
