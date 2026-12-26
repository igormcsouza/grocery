"""Receipts: import (QR/key through the SEFAZ client, or lines read from a photo), review against the list, delete."""

import hashlib
import json
from datetime import date
from typing import Any

from app.core.db import Household, plain, public
from app.core.exceptions import Conflict, NotFound
from app.core.money import line_total, parse_centavos, parse_quantity
from app.items import service as items
from app.items.constants import UNIT_MAP
from app.items.products import add_aliases, match_alias, resolve_product
from app.receipts import client, parser
from app.receipts.schemas import ReceiptLine


def warnings_for(lines: list[ReceiptLine], total: int | None) -> list[str]:
    """Totals that do not add up are flagged for the user to confirm; the data may be altered (plain HTTP) or misread."""
    out = []
    for n, ln in enumerate(lines):
        expected = line_total(parse_quantity(ln.quantity), int(ln.unit_price))
        if abs(expected - int(ln.total)) > 1:
            out.append(f"linha {n + 1}: quantidade x preço ({expected}) difere do total da linha ({ln.total})")
    if total is not None and abs(sum(int(ln.total) for ln in lines) - total) > len(lines):
        out.append(f"soma das linhas ({sum(int(ln.total) for ln in lines)}) difere do total ({total})")
    return out


def view(receipt: dict[str, Any]) -> dict[str, Any]:
    return plain(public(receipt))


def get_receipt(h: Household, key: str) -> dict[str, Any]:
    row = h.get(f"RECEIPT#{key}")
    if not row:
        raise NotFound("receipt not found")
    return row


def store_receipt(
    h: Household,
    key: str,
    source: str,
    lines: list[ReceiptLine],
    total: int | None,
    today: date,
    purchased_on: str | None = None,
    paid_credit: int | None = None,
) -> dict[str, Any]:
    """Idempotent on the receipt key: importing twice changes nothing. `purchased_on` and `paid_credit` are what the
    receipt itself says; None when it could not be read."""
    existing = h.get(f"RECEIPT#{key}")
    if existing:
        return {**view(existing), "duplicate": True}
    warnings = warnings_for(lines, total)
    clean = [
        {
            "code": ln.code, "description": str(ln.description), "quantity": parse_quantity(ln.quantity),
            "unit": UNIT_MAP.get(str(ln.unit).lower(), "un"), "unit_price": parse_centavos(ln.unit_price),
            "total": parse_centavos(ln.total),
        }
        for ln in lines
    ]  # fmt: skip
    if purchased_on and purchased_on > today.isoformat():  # a receipt from the future was misread
        purchased_on = None
    op = h.put_op(
        f"RECEIPT#{key}",
        key=key,
        source=source,
        status="pending",
        lines=clean,
        total=total,
        warnings=warnings,
        date=today.isoformat(),
        purchased_on=purchased_on,
        paid_credit=paid_credit,
    )
    h.write_spending(op)
    return view(op["Put"]["Item"])


def import_receipt_qr(h: Household, url: str, today: date) -> dict[str, Any]:
    key, _ = client.parse_request(url)
    if existing := h.get(f"RECEIPT#{key}"):  # already imported: no fetch, nothing changes
        return {**view(existing), "duplicate": True}
    parsed = parser.parse(client.fetch(url))
    lines = [ReceiptLine(**ln) for ln in parsed["lines"]]
    return store_receipt(h, key, "qr", lines, parsed["total"], today, parsed["purchased_on"], parsed["paid_credit"])


def submit_receipt_lines(
    h: Household, lines: list[ReceiptLine], total: int | None, today: date, key: str | None = None
) -> dict[str, Any]:
    """Photo fallback: the chat model read the lines. Without an access key, the content hash is the key."""
    raw = [ln.model_dump(exclude_unset=True) for ln in lines]
    key = key or hashlib.sha256(json.dumps([raw, total], sort_keys=True, default=str).encode()).hexdigest()[:44]
    return store_receipt(h, key, "photo", lines, total, today)


def _match_line(h: Household, line: dict[str, Any]) -> str | None:
    for text in (line.get("code"), line["description"]):
        if pid := match_alias(h, text):
            return pid
    return None


def review(h: Household, receipt: dict[str, Any]) -> dict[str, Any]:
    lines = [{**ln, "index": n, "product_id": _match_line(h, ln)} for n, ln in enumerate(receipt["lines"])]
    matched = {ln["product_id"] for ln in lines if ln["product_id"]}
    live = items.live_items(h)
    return plain(
        {
            "receipt": {k: v for k, v in receipt.items() if k not in ("PK", "SK", "lines")},
            "lines": lines,
            "unticked_on_receipt": [i["id"] for i in live if not i["checked"] and i["product_id"] in matched],
            "ticked_missing_from_receipt": [
                i["id"] for i in live if i["checked"] and not i["extra"] and i["product_id"] not in matched
            ],
            "unmatched_lines": [ln["index"] for ln in lines if not ln["product_id"]],
        }
    )


def review_receipt(h: Household, key: str, alias_map: dict[str, str] | None = None) -> dict[str, Any]:
    """Match receipt lines to products and propose what to confirm. `alias_map` ({receipt text or code: pt-BR
    product name}) teaches the matcher and is remembered."""
    receipt = get_receipt(h, key)
    for text, product_name in (alias_map or {}).items():
        product = resolve_product(h, product_name)
        add_aliases(h, product["id"], [text])
    return review(h, receipt)


def list_receipts(h: Household) -> list[dict[str, Any]]:
    """Receipts imported but not yet used to close a trip (the ones saved offline end up here once imported)."""
    pending = [r for r in h.query("RECEIPT#") if r["status"] == "pending"]
    return plain(
        [
            {
                "key": r["key"],
                "date": r["date"],
                "total": r.get("total"),
                "lines": len(r["lines"]),
                "source": r["source"],
                "warnings": r["warnings"],
            }
            for r in sorted(pending, key=lambda r: r["date"], reverse=True)
        ]
    )


def delete_receipt(h: Household, key: str) -> dict[str, int]:
    receipt = get_receipt(h, key)
    if receipt["status"] == "applied":
        raise Conflict("this receipt belongs to a closed trip: delete the trip instead")
    h.write_spending({"Delete": h.key(receipt["SK"])})
    return {"deleted": 1}
