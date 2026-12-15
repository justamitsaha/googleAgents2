"""Reusable skill script to identify the N worst-declining SKUs."""

from __future__ import annotations

from typing import Any


def top_declining_skus(products: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """Return the `limit` products with the lowest (most negative) change_pct."""
    return sorted(products, key=lambda item: float(item["change_pct"]))[:limit]
