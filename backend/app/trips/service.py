"""Trips: the close flow (two questions before anything is saved), the "Esqueceu algo?" and "Como pagou?" answers, deleting
and spending. Spending is always summed from the trips themselves, never cached (ADR-027)."""

import uuid
from datetime import date
from typing import Any

from app.core.db import Household, plain, public
from app.core.exceptions import Invalid, NotFound, Unprocessable
from app.core.money import parse_centavos
from app.items import service as items
from app.items.products import resolve_product
from app.items.schemas import CheckChange, ItemSpec
from app.items.totals import totals
from app.prices.service import record_price
from app.receipts import service as receipts

MAX_MONTHS = 36  # one backfill call
ASK_PAYMENT = "Como pagou? Débito/Pix ou crédito?"


def _trip_view(trip: dict[str, Any]) -> dict[str, Any]:
    """Trips closed before ADR-027 have no purchase date or payment split: they read as bought the day they were closed,
    paid without a credit card. Nothing is backfilled."""
    t = plain(public(trip))
    credit = t.get("paid_credit") or 0
    return t | {
        "purchased_on": t.get("purchased_on") or t["closed_at"],
        "paid_credit": credit,
        "paid_cash": (t.get("total_paid") or 0) - credit,
    }


def _check_credit(paid_credit: int, total_paid: int | None) -> int:
    parse_centavos(paid_credit, "paid_credit")
    if total_paid is None:
        raise Invalid("a trip without a total paid has nothing to split")
    if paid_credit > total_paid:
        raise Invalid("paid_credit cannot be more than the total paid")
    return paid_credit


def _record_receipt_purchases(h: Household, receipt: dict[str, Any], review: dict[str, Any], day: str, trip_id: str) -> None:
    for ln in review["lines"]:
        pid = ln["product_id"]
        if not pid:  # unmatched lines are never dropped: they become products so price history keeps them
            product = resolve_product(
                h, ln["description"].lower(), unit=ln["unit"], aliases=[ln["code"]] if ln.get("code") else None
            )
            pid = product["id"]
        record_price(h, pid, day, "receipt", ln["unit"], int(ln["unit_price"]), market=receipt.get("market"), trip_id=trip_id)


def close_trip(h: Household, today: date, receipt_key: str | None = None, market: str | None = None, total_paid: int | None = None,
               bought_item_ids: list[str] | None = None, confirm_ticked: list[str] | None = None,
               leftovers: dict[str, str] | None = None, keep_all: bool = False, not_bought_item_ids: list[str] | None = None,
               paid_credit: int | None = None) -> dict[str, Any]:  # fmt: skip
    """Two questions come back to the caller before anything is saved: receipt mismatches, then leftovers.
    Resubmit with the answers; nothing changes until both are settled. How it was paid never blocks: when neither the
    caller nor the receipt says, everything counts as debit/Pix/cash and the result carries `ask_payment`."""
    receipt = receipts.get_receipt(h, receipt_key) if receipt_key else None
    if receipt and receipt["status"] == "applied":
        return {"status": "closed", "trip": _trip_view(h.get(f"TRIP#{receipt['trip_id']}")), "duplicate": True}  # type: ignore[arg-type]
    parse_centavos(total_paid, "total_paid")
    paid = total_paid if total_paid is not None else plain((receipt or {}).get("total"))
    if paid_credit is not None:
        _check_credit(paid_credit, paid)  # before anything is written
    for iid in bought_item_ids or []:  # "mark bought" for unticked items found on the receipt
        items.set_checked(h, [CheckChange(id=iid, checked=True)])
    review = receipts.review(h, receipt) if receipt else None
    if review:
        # an unticked item that is on the receipt needs an answer: bought after all, or "not bought" (someone else's, another product)
        pending_bought = [
            i for i in review["unticked_on_receipt"] if i not in (bought_item_ids or []) and i not in (not_bought_item_ids or [])
        ]
        pending_missing = [i for i in review["ticked_missing_from_receipt"] if i not in (confirm_ticked or [])]
        if pending_bought or pending_missing:
            return {
                "status": "needs_review",
                "unticked_on_receipt": pending_bought,
                "ticked_missing_from_receipt": pending_missing,
            }
    live = items.live_items(h)
    undecided = [i for i in live if not i["checked"] and i["id"] not in (leftovers or {})]
    if undecided and not keep_all:
        return {"status": "needs_leftover_decision", "unticked": [{"id": i["id"], "name": i["name"]} for i in undecided]}
    trip_id, day = uuid.uuid4().hex, today.isoformat()
    views = [items.view(h, i, today) for i in live]
    estimate = totals([v for v in views if not v["extra"]] or [])["full_list"]
    bought = [i for i in live if i["checked"]]
    if receipt and review:
        _record_receipt_purchases(h, receipt, review, day, trip_id)
    recorded = {ln["product_id"] for ln in (review["lines"] if review else []) if ln["product_id"]}
    for i in bought:  # purchase history for ticked items the receipt did not price (no receipt, or not on it)
        if i["product_id"] not in recorded:
            record_price(h, i["product_id"], day, "trip", i["unit"], i.get("unit_price"), trip_id=trip_id)
    items.remove_items(h, [i["id"] for i in bought])
    items.remove_items(h, [i["id"] for i in live if not i["checked"] and (leftovers or {}).get(i["id"]) == "remove"])
    known = paid_credit if paid_credit is not None else plain((receipt or {}).get("paid_credit"))
    credit = min(known or 0, paid or 0)  # a total typed by hand may be lower than what the receipt says went on credit
    trip = h.put_op(
        f"TRIP#{trip_id}", id=trip_id, status="closed", market=market, closed_at=day, estimate=estimate,
        purchased_on=(receipt or {}).get("purchased_on") or day, total_paid=paid, paid_cash=(paid or 0) - credit, paid_credit=credit,
        receipt_key=receipt_key, items=[{"name": i["name"], "quantity": i["quantity"], "unit": i["unit"], "extra": i["extra"]} for i in bought],
    )  # fmt: skip
    ops = [trip]
    if receipt:
        ops.append({"Update": {
            **h.key(f"RECEIPT#{receipt_key}"),
            "UpdateExpression": "SET #s = :a, trip_id = :t",
            "ExpressionAttributeNames": {"#s": "status"},
            "ExpressionAttributeValues": {":a": "applied", ":t": trip_id},
        }})  # fmt: skip
    h.write_spending(*ops)
    asks = {"ask_payment": ASK_PAYMENT} if known is None and paid else {}
    return {"status": "closed", "trip": _trip_view(trip["Put"]["Item"]), "ask": "Esqueceu algo?", **asks}


def set_trip_payment(h: Household, trip_id: str, paid_credit: int) -> dict[str, Any]:
    """The answer to "Como pagou?": how much of the total went on a credit card; the rest is debit, Pix or cash."""
    trip = h.get(f"TRIP#{trip_id}")
    if not trip:
        raise NotFound("trip not found")
    total = plain(trip.get("total_paid"))
    cash = (total or 0) - _check_credit(paid_credit, total)
    h.write_spending({"Update": {
        **h.key(f"TRIP#{trip_id}"),
        "UpdateExpression": "SET paid_credit = :c, paid_cash = :d",
        "ConditionExpression": "attribute_exists(PK)",  # deleted meanwhile: never bring back a stub
        "ExpressionAttributeValues": {":c": paid_credit, ":d": cash},
    }})  # fmt: skip
    return _trip_view({**trip, "paid_credit": paid_credit, "paid_cash": cash})


def list_trips(h: Household) -> list[dict[str, Any]]:
    trips = sorted(_trips(h), key=lambda t: (t["purchased_on"], t["closed_at"]), reverse=True)
    keys = ("id", "closed_at", "purchased_on", "market", "total_paid", "paid_cash", "paid_credit", "receipt_key", "forgot")
    return [{k: t.get(k) for k in keys} for t in trips]


def delete_trip(h: Household, trip_id: str) -> dict[str, int]:
    """Removes a closed trip, its receipt and the purchases and prices it recorded (so spending, estimates and
    suggestions forget it). The receipt can be imported again afterwards."""
    trip = h.get(f"TRIP#{trip_id}")
    if not trip:
        raise NotFound("trip not found")
    rows = [p for p in h.query("PRICE#") if p.get("trip_id") == trip_id]
    if trip.get("receipt_key") and (receipt := h.get(f"RECEIPT#{trip['receipt_key']}")):
        rows.append(receipt)
    deleted = h.delete(rows)
    h.write_spending({"Delete": h.key(trip["SK"])})  # the trip goes last, so a delete that failed half way can be retried
    return {"deleted": deleted + 1}


def answer_forgot(h: Household, trip_id: str, names_in: list[str], today: date) -> dict[str, Any]:
    """The answer to "Esqueceu algo?": saved on the trip (an empty list is the answer "no"); what was forgotten goes
    straight onto the list. Answering again replaces the answer; items are never added twice."""
    if not h.get(f"TRIP#{trip_id}"):
        raise NotFound("trip not found")
    names = [n.strip() for n in names_in if n.strip()]
    before = {i["id"] for i in items.live_items(h)}
    added = items.add_items(h, f"forgot-{trip_id}", [ItemSpec(name=n) for n in names], today) if names else []
    h.t.update_item(
        Key={"PK": h.pk, "SK": f"TRIP#{trip_id}"},
        UpdateExpression="SET forgot = :f",
        ExpressionAttributeValues={":f": names},
    )
    return {"forgot": names, "added": [a["name"] for a in added if a.get("id") and a["id"] not in before]}


def _trips(h: Household) -> list[dict[str, Any]]:
    return [_trip_view(t) for t in h.query("TRIP#", consistent=True)]


def _spending(trips: list[dict[str, Any]], start: str, end: str) -> dict[str, Any]:
    """The one place spending is summed: closed trips whose purchase date is within [start, end]."""
    trips = [t for t in trips if start <= t["purchased_on"] <= end]
    paid = [t["total_paid"] for t in trips if t.get("total_paid") is not None]
    answered = [t["forgot"] for t in trips if t.get("forgot") is not None]
    return {
        "forgot_nothing": sum(1 for f in answered if not f),
        "forgot_something": sum(1 for f in answered if f),
        "forgot_unanswered": len(trips) - len(answered),
        "start": start, "end": end, "trips": len(trips), "total_paid": sum(paid), "trips_without_total": len(trips) - len(paid),
        "paid_cash": sum(t["paid_cash"] for t in trips), "paid_credit": sum(t["paid_credit"] for t in trips),
        "last_purchase_on": max((t["purchased_on"] for t in trips), default=None),
        "by_trip": [
            {"id": t["id"], "date": t["purchased_on"], "market": t.get("market"), "total_paid": t.get("total_paid"),
             "paid_cash": t["paid_cash"], "paid_credit": t["paid_credit"]}
            for t in trips
        ],
    }  # fmt: skip


def get_spending(h: Household, start: str, end: str) -> dict[str, Any]:
    return _spending(_trips(h), start, end)


def _months(first: str, last: str) -> list[str]:
    a, b = (int(m[:4]) * 12 + int(m[5:]) - 1 for m in (first, last))
    if not 0 <= b - a < MAX_MONTHS:
        raise Unprocessable(f"the range must go from `from` to `to`, at most {MAX_MONTHS} months")
    return [f"{n // 12:04d}-{n % 12 + 1:02d}" for n in range(a, b + 1)]


def monthly_spending(h: Household, month: str | None, first: str | None, last: str | None) -> dict[str, Any]:
    """Spending per calendar month for a connected app: one `month`, or every month from `first` to `last`.
    Purchase dates are already local (America/Sao_Paulo), so a month is a plain date prefix."""
    if month and not first and not last:
        months = [month]
    elif first and last and not month:
        months = _months(first, last)
    else:
        raise Unprocessable("pass either `month`, or both `from` and `to`")
    version, updated_at = h.spending_version()  # read before the trips: a change in between is picked up next time
    trips = _trips(h)
    stamp = {"spending_version": version, "updated_at": updated_at}
    out = [{"month": m, **_spending(trips, f"{m}-01", f"{m}-31"), **stamp} for m in months]
    return out[0] if month else {"from": first, "to": last, "months": out, **stamp}
