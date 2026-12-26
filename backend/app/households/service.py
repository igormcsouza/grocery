"""Households: resolving the caller's own, invites and joining, and wiping one."""

import secrets
import time
import uuid
from typing import Any

from app.core.db import VERSION, Household, Store
from app.core.exceptions import Conflict, Invalid, NotFound
from app.households.constants import INVITE_TTL, RESET_PHRASE


def household_id_of(table: Any, sub: str) -> str | None:
    """The household `sub` belongs to right now, or None before the first sign-in. Never creates one."""
    row = table.get_item(Key={"PK": f"USER#{sub}", "SK": "META"}, ConsistentRead=True).get("Item")
    return row["household_id"] if row else None


def household_for(store: Store, sub: str) -> Household:
    if hid := household_id_of(store.t, sub):
        return store.household(hid)
    hid = uuid.uuid4().hex  # first sign-in: a household of one; others join with an invite code
    store.t.put_item(Item={"PK": f"USER#{sub}", "SK": "META", "household_id": hid})
    store.t.put_item(Item={"PK": f"HOUSEHOLD#{hid}", "SK": f"MEMBER#{sub}", "role": "owner"})
    return store.household(hid)


def join(store: Store, sub: str, code: str) -> Household:
    inv = store.t.get_item(Key={"PK": f"INVITE#{code}", "SK": "META"}).get("Item")
    if not inv:
        raise NotFound("invite code is invalid or expired")
    current = household_for(store, sub)
    if current.id != inv["household_id"]:
        if current.query("ITEM#") or current.query("TRIP#"):
            raise Conflict("this account already has its own list")
        store.t.delete_item(Key={"PK": f"HOUSEHOLD#{current.id}", "SK": f"MEMBER#{sub}"})
        store.t.put_item(Item={"PK": f"USER#{sub}", "SK": "META", "household_id": inv["household_id"]})
        store.t.put_item(Item={"PK": f"HOUSEHOLD#{inv['household_id']}", "SK": f"MEMBER#{sub}", "role": "member"})
    return store.household(inv["household_id"])


def member_count(h: Household) -> int:
    return len(h.query("MEMBER#"))


def invite(h: Household) -> str:
    code = secrets.token_urlsafe(8)
    h.t.put_item(Item={"PK": f"INVITE#{code}", "SK": "META", "household_id": h.id, "ttl": int(time.time()) + INVITE_TTL})
    return code


def reset_household(h: Household, confirm: str) -> dict[str, int]:
    """Wipes the household's list, products, prices, trips and receipts. Members and their access stay."""
    if confirm != RESET_PHRASE:
        raise Invalid(f'to erase everything, confirm with exactly "{RESET_PHRASE}"')
    rows = [r for r in h.query("") if not r["SK"].startswith("MEMBER#") and r["SK"] != VERSION]
    deleted = h.delete(rows)
    h.write_spending()  # the counter is kept and moves on: restarting it could hide the change from a connected app
    return {"deleted": deleted}
