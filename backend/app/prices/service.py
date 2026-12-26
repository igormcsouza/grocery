"""Price history and estimates: receipt prices first (median of the last purchases), else the latest web quote."""

import statistics
import uuid
from datetime import date
from typing import Any

from app.core.db import Household
from app.core.money import parse_centavos
from app.items.products import check_unit, resolve_product
from app.prices.constants import COUNTED, ESTIMATE_SAMPLES, STALE_DAYS


def price_history(h: Household, pid: str) -> list[dict[str, Any]]:
    return h.query(f"PRICE#{pid}#")


def comparable_units(a: str | None, b: str) -> bool:
    return a == b or (a in COUNTED and b in COUNTED)


def estimate_price(history: list[dict[str, Any]], unit: str, today: date) -> dict[str, Any] | None:
    """history: PRICE records of one product. Receipt prices first (median and range of the last 5 comparable
    purchases), else the latest web quote, else None ("sem preço"). Only the same kind of unit is comparable."""
    comparable = sorted(
        (h for h in history if comparable_units(h.get("unit"), unit) and h.get("unit_price") is not None), key=lambda h: h["date"]
    )
    receipts = [h for h in comparable if h["source"] == "receipt"][-ESTIMATE_SAMPLES:]
    chosen, source = (receipts, "receipt") if receipts else ([h for h in comparable if h["source"] == "web"][-1:], "web")
    if not chosen:
        return None
    prices = [int(h["unit_price"]) for h in chosen]
    last = date.fromisoformat(chosen[-1]["date"])
    return {
        "unit_price": int(statistics.median(prices)),
        "low": min(prices),
        "high": max(prices),
        "source": source,
        "date": chosen[-1]["date"],
        "stale": (today - last).days > STALE_DAYS,
        "approx": any(h.get("unit") != unit for h in chosen),  # priced in a different (but compatible) unit: shown as ≈
    }


def estimate(h: Household, pid: str, unit: str, today: date) -> dict[str, Any] | None:
    return estimate_price(price_history(h, pid), unit, today)


def record_price(h: Household, pid: str, day: str, source: str, unit: str, unit_price: int | None, **extra: Any) -> None:
    rid = uuid.uuid4().hex
    attrs = {"product_id": pid, "date": day, "source": source, "unit": unit, **extra}
    if unit_price is not None:
        attrs["unit_price"] = unit_price
    h.put(f"PRICE#{pid}#{day}#{rid}", **{k: v for k, v in attrs.items() if v is not None})


def save_price_quote(
    h: Household, name: str, unit: str, unit_price: int, source_url: str, today: date, market: str | None = None
) -> dict[str, Any]:
    product = resolve_product(h, name, unit=check_unit(unit))
    record_price(h, product["id"], today.isoformat(), "web", unit, parse_centavos(unit_price), url=source_url, market=market)
    h.touch_spending()  # a new quote can change the open list's forecast
    return {"product": product["name"], "unit": unit, "unit_price": unit_price, "source": "web", "date": today.isoformat()}
