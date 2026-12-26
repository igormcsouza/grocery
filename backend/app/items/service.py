"""The shopping list: items (idempotent adds, conditional edits), sections, the assembled list and suggestions."""

import uuid
from datetime import date
from typing import Any

from app.core.db import Household, plain, public
from app.core.exceptions import Conflict, Invalid, NotFound
from app.core.money import parse_centavos, parse_quantity
from app.items.constants import SECTIONS
from app.items.products import check_section, check_unit, normalize, resolve_product
from app.items.schemas import CheckChange, ItemSpec, ItemUpdate
from app.items.suggestions import suggestions
from app.items.totals import totals
from app.prices import service as prices


def live_items(h: Household) -> list[dict[str, Any]]:
    return [i for i in h.query("ITEM#") if not i.get("deleted")]


def view(h: Household, item: dict[str, Any], today: date) -> dict[str, Any]:
    price, source, rng, stale, approx, pdate = item.get("unit_price"), item.get("price_source"), None, False, False, None
    if price is None:
        est = prices.estimate(h, item["product_id"], item["unit"], today)
        if est:
            price, source, stale, approx, pdate = est["unit_price"], est["source"], est["stale"], est["approx"], est["date"]
            rng = [est["low"], est["high"]]
    return plain(
        {
            **public(item),
            "effective_price": price,
            "price_source": source,
            "price_range": rng,
            "price_stale": stale,
            "price_approx": approx,
            "price_date": pdate,
        }
    )


def add_items(h: Household, op_id: str, items: list[ItemSpec], today: date) -> list[dict[str, Any]]:
    """Idempotent: the same op_id adds nothing twice (item ids derive from it)."""
    if not op_id or not items:
        raise Invalid("operation_id and at least one item are required")
    parsed = [  # validate the whole batch first: a bad item must not leave the others half-added
        (spec, check_unit(spec.unit), parse_quantity(spec.quantity), parse_centavos(spec.unit_price),
         check_section(spec.section) if spec.section else None)
        for spec in items
    ]  # fmt: skip
    listed = {i["product_id"] for i in live_items(h) if not i["extra"]}
    out = []
    for n, (spec, unit, qty, price, section) in enumerate(parsed):
        # the id derives from the operation AND the item, so a retry is idempotent but a different item is never swallowed
        iid = uuid.uuid5(uuid.NAMESPACE_URL, f"{h.id}:{op_id}:{n}:{normalize(spec.name)}").hex
        if (done := h.get(f"ITEM#{iid}")) and not done.get("deleted"):
            out.append(view(h, done, today))  # a retry of the same operation: keep what is stored
            continue
        product = resolve_product(h, spec.name, section, unit, spec.aliases)
        if not spec.extra and product["id"] in listed:
            out.append({"name": product["name"], "status": "already_listed"})
            continue
        listed.add(product["id"])
        attrs: dict[str, Any] = {
            "id": iid, "product_id": product["id"], "name": product["name"], "section": product["section"],
            "quantity": qty, "unit": unit, "checked": spec.extra,  # extras go into the cart ticked
            "extra": spec.extra, "version": 1, "qty_rev": 1, "deleted": False,
        }  # fmt: skip
        if price is not None:
            attrs["unit_price"], attrs["price_source"] = price, "typed"
        elif spec.extra and (est := prices.estimate(h, product["id"], unit, today)):
            attrs["unit_price"], attrs["price_source"] = est["unit_price"], est["source"]  # last known, shopper may correct
        h.t.put_item(Item={"PK": h.pk, "SK": f"ITEM#{iid}", **attrs})
        h.touch_spending()
        out.append(view(h, attrs, today))
    return out


def _item(h: Household, iid: str) -> dict[str, Any]:
    item = h.get(f"ITEM#{iid}")
    if not item or item.get("deleted"):
        raise NotFound("item not found")
    return item


def update_items(h: Household, updates: list[ItemUpdate], today: date) -> list[dict[str, Any]]:
    out = []
    for u in updates:
        sent = u.model_fields_set
        item = _item(h, u.id)
        changes: dict[str, Any] = {}
        if "name" in sent:
            p = resolve_product(h, u.name, u.section, u.unit if "unit" in sent else item["unit"])  # type: ignore[arg-type]
            changes.update(product_id=p["id"], name=p["name"], section=p["section"])
        elif "section" in sent:
            changes["section"] = check_section(u.section)  # type: ignore[arg-type]
        if "quantity" in sent:
            changes["quantity"] = parse_quantity(u.quantity)
        if "unit" in sent:
            changes["unit"] = check_unit(u.unit)  # type: ignore[arg-type]
        if "unit_price" in sent:
            price = parse_centavos(u.unit_price)
            changes["unit_price"] = price
            changes["price_source"] = "typed" if price is not None else None
        if not changes:
            out.append(view(h, item, today))
            continue
        qty_changed = bool({"quantity", "unit"} & changes.keys())
        item = _write(h, item, changes, qty_changed, u.expected_version)
        h.touch_spending()
        out.append(view(h, item, today))
    return out


def _write(h: Household, item: dict, changes: dict[str, Any], qty_changed: bool, expected: int | None) -> dict:
    sets = {**changes, "version": item["version"] + 1, "qty_rev": item["qty_rev"] + qty_changed}
    names = {f"#{k}": k for k in sets}
    values = {f":{k}": v for k, v in sets.items()}
    values[":cur"] = expected if expected is not None else item["version"]
    try:  # conditional on version: a concurrent edit never gets silently overwritten
        h.t.update_item(
            Key={"PK": h.pk, "SK": f"ITEM#{item['id']}"},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in sets),
            ConditionExpression="#version = :cur AND #deleted = :f",
            ExpressionAttributeNames={**names, "#deleted": "deleted"},
            ExpressionAttributeValues={**values, ":f": False},
        )
    except h.conditional_failed:
        raise Conflict("item changed or was removed; reload and retry") from None
    return {**item, **sets}


def remove_items(h: Household, ids: list[str]) -> list[str]:
    """A real delete: nothing of a removed item stays behind. Its product (and aliases) go too unless something else
    still needs them: a purchase history or another listed item."""
    for iid in ids:
        if item := h.get(f"ITEM#{iid}"):
            h.delete([item])
            _forget_unused_product(h, item["product_id"])
            h.touch_spending()
    return ids


def _forget_unused_product(h: Household, pid: str) -> None:
    if prices.price_history(h, pid) or any(i["product_id"] == pid for i in live_items(h)):
        return
    rows = [a for a in h.query("ALIAS#") if a["product_id"] == pid]
    h.delete([*rows, {"PK": h.pk, "SK": f"PRODUCT#{pid}"}])  # deleting a missing key is a no-op


def set_checked(h: Household, changes: list[CheckChange]) -> list[dict[str, Any]]:
    """Idempotent tick/untick. A tick made offline on a removed item, or on one whose quantity changed since
    (`base_qty_rev`), is reported as a conflict for the shopper to resolve instead of being applied."""
    out = []
    for c in changes:
        item = h.get(f"ITEM#{c.id}")
        if not item or item.get("deleted"):
            out.append({"id": c.id, "status": "conflict", "reason": "removed"})
        elif c.base_qty_rev is not None and int(item["qty_rev"]) != c.base_qty_rev:
            out.append({"id": c.id, "status": "conflict", "reason": "quantity_changed", "quantity": plain(item["quantity"])})
        else:
            if item["checked"] != c.checked:
                h.t.update_item(
                    Key={"PK": h.pk, "SK": f"ITEM#{c.id}"},
                    UpdateExpression="SET checked = :c, version = version + :one",
                    ExpressionAttributeValues={":c": c.checked, ":one": 1},
                )
                h.touch_spending()
            out.append({"id": c.id, "status": "ok", "checked": c.checked})
    return out


def section_order(h: Household) -> list[str]:
    row = h.get("SETTINGS#sections")
    return list(row["order"]) if row else list(SECTIONS)


def set_section_order(h: Household, order: list[str]) -> list[str]:
    if sorted(order) != sorted(SECTIONS):
        raise Invalid("order must list every section exactly once")
    h.put("SETTINGS#sections", order=order)
    return order


def get_list(h: Household, today: date) -> dict[str, Any]:
    items = [view(h, i, today) for i in live_items(h)]
    order = section_order(h)
    items.sort(key=lambda i: (order.index(i["section"]) if i["section"] in order else len(order), i["name"].lower()))
    groups: dict[str, list] = {}
    for i in items:
        groups.setdefault(i["section"], []).append(i)
    return plain(
        {
            "sections": [{"name": s, "items": groups[s]} for s in order if s in groups]
            + [{"name": s, "items": v} for s, v in groups.items() if s not in order],
            "totals": totals(items),
            "remaining": [i["name"] for i in items if not i["checked"]],  # "Ainda faltam"
            "suggestions": suggestions(h, today, {i["product_id"] for i in items if not i["extra"]}),
        }
    )


def forecast(h: Household, today: date) -> dict[str, Any]:
    """What the open list is expected to cost, for a connected app (ADR-028): the list totals over the items still to buy
    (not ticked, not extras). Items without a known price are left out of `estimate` and counted."""
    version, updated_at = h.spending_version()  # before the items: a change in between is picked up next time
    todo = [v for i in live_items(h) if not (v := view(h, i, today))["checked"] and not v["extra"]]
    t = totals(todo)
    return {
        "estimate": t["full_list"], "items": len(todo), "items_without_price": t["missing_price"],
        "spending_version": version, "updated_at": updated_at,
    }  # fmt: skip


def confirm_suggestion(h: Household, product_id: str, op_id: str, today: date) -> list[dict[str, Any]]:
    product = h.get(f"PRODUCT#{product_id}")
    if not product:
        raise NotFound("product not found")
    return add_items(h, op_id, [ItemSpec(name=product["name"], unit=product["unit"])], today)


def dismiss_suggestion(h: Household, product_id: str, today: date) -> None:
    if not h.get(f"PRODUCT#{product_id}"):
        raise NotFound("product not found")
    h.t.update_item(
        Key={"PK": h.pk, "SK": f"PRODUCT#{product_id}"},
        UpdateExpression="SET dismissed_at = :d",
        ExpressionAttributeValues={":d": today.isoformat()},
    )
