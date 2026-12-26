"""List totals. Pure: no I/O."""

from decimal import Decimal
from typing import Any

from app.core.money import line_total


def totals(items: list[dict[str, Any]]) -> dict[str, Any]:
    """items: live items, each with `effective_price` (centavos or None). Extras never count in the full list;
    items without a price are left out and counted."""
    out = {"full_list": 0, "ticked_list": 0, "ticked_extras": 0, "in_cart": 0, "missing_price": 0, "missing_price_in_cart": 0}
    for it in items:
        price = it.get("effective_price")
        if price is None:
            out["missing_price"] += 1
            out["missing_price_in_cart"] += it["checked"]
            continue
        value = line_total(Decimal(str(it["quantity"])), price)
        if not it["extra"]:
            out["full_list"] += value
        if it["checked"]:
            out["ticked_extras" if it["extra"] else "ticked_list"] += value
    out["in_cart"] = out["ticked_list"] + out["ticked_extras"]
    return out
