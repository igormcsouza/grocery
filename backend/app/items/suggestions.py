"""Suggestions: products bought regularly that are not on the list while due again."""

import statistics
from datetime import date
from decimal import Decimal
from typing import Any

from app.core.db import Household
from app.items.constants import DUE_RATIO, MAX_DEVIATION, MIN_PURCHASES


def suggest(purchase_dates: list[str], today: date, dismissed_at: str | None = None) -> dict[str, Any] | None:
    """purchase_dates: ISO dates of purchases of one product. Returns the suggestion facts or None."""
    days = sorted({date.fromisoformat(d) for d in purchase_dates})
    if len(days) < MIN_PURCHASES:
        return None
    if dismissed_at and days[-1] <= date.fromisoformat(dismissed_at):  # dismissed until the next purchase
        return None
    gaps = [(b - a).days for a, b in zip(days, days[1:], strict=False)]
    interval = Decimal(str(statistics.median(gaps)))
    deviation = Decimal(str(statistics.median(abs(g - float(interval)) for g in gaps)))
    since = (today - days[-1]).days
    if interval == 0 or since < DUE_RATIO * interval or deviation > MAX_DEVIATION * interval:
        return None
    return {"days_since_last": since, "typical_interval_days": float(interval), "purchases": len(days)}


def suggestions(h: Household, today: date, listed: set[str]) -> list[dict[str, Any]]:
    by_product: dict[str, list[str]] = {}
    for p in h.query("PRICE#"):
        if p["source"] in ("receipt", "trip"):  # purchases, not web quotes
            by_product.setdefault(p["product_id"], []).append(p["date"])
    out = []
    for pid, days in by_product.items():
        product = h.get(f"PRODUCT#{pid}")
        if pid in listed or not product:
            continue
        facts = suggest(days, today, product.get("dismissed_at"))
        if facts:
            out.append({"product_id": pid, "name": product["name"], **facts})
    return out
