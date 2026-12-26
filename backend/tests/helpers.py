"""Test helpers: build the typed inputs the services take from plain dicts."""

import base64
import hashlib
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.items import service as items_service
from app.items.schemas import CheckChange, ItemSpec, ItemUpdate
from app.receipts import service as receipts_service
from app.receipts.schemas import ReceiptLine
from app.trips import service as trips_service

TODAY = date(2026, 12, 1)


def add_items(h, op: str, specs: list[dict[str, Any]], today: date = TODAY):
    return items_service.add_items(h, op, [ItemSpec(**s) for s in specs], today)


def update_items(h, updates: list[dict[str, Any]], today: date = TODAY):
    return items_service.update_items(h, [ItemUpdate(**u) for u in updates], today)


def set_checked(h, changes: list[dict[str, Any]]):
    return items_service.set_checked(h, [CheckChange(**c) for c in changes])


def store_receipt(h, key: str, source: str, lines: list[dict[str, Any]], total: int | None, today: date = TODAY):
    return receipts_service.store_receipt(h, key, source, [ReceiptLine(**ln) for ln in lines], total, today)


def submit_receipt_lines(h, lines: list[dict[str, Any]], total: int | None, today: date = TODAY, key: str | None = None):
    return receipts_service.submit_receipt_lines(h, [ReceiptLine(**ln) for ln in lines], total, today, key)


REDIRECT = "https://claude.ai/api/mcp/auth_callback"


def add(h, op, *items):
    return add_items(h, op, list(items), TODAY)


def line(desc, price, qty="1", unit="UN", code=None):
    from decimal import Decimal

    from app.core.money import line_total

    return {
        "code": code,
        "description": desc,
        "quantity": qty,
        "unit": unit,
        "unit_price": price,
        "total": line_total(Decimal(qty), price),
    }


def receipt(h, key, lines, day="2026-11-20", total=None):
    r = store_receipt(
        h, key, "photo", lines, total if total is not None else sum(ln["total"] for ln in lines), date.fromisoformat(day)
    )
    for ln in lines:  # teach the matcher, as review_receipt would
        receipts_service.review_receipt(h, key, {ln["description"]: ln["description"].lower()})
    trips_service.close_trip(h, date.fromisoformat(day), key, keep_all=True)
    return r


def closed_trip(h, key="d1", day="2026-11-20"):
    receipt(h, key, [line("café", 1590)], day)
    return trips_service.list_trips(h)[0]


def login(client, sub="alex"):
    return {"Authorization": f"Bearer {client.post('/api/dev/token', params={'sub': sub}).json()['token']}"}


# -- MCP: the whole OAuth dance, then tools over the wire ----------------------------------------------------------
def pkce():
    verifier = "v" * 64
    return verifier, base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def connect(client, sub="alex", redirect="https://claude.ai/api/mcp/auth_callback"):
    cid = client.post("/oauth/register", json={"client_name": "Claude", "redirect_uris": [redirect]}).json()["client_id"]
    verifier, challenge = pkce()
    r = client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": cid,
            "redirect_uri": redirect,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "s",
            "scope": "grocery:mcp",
        },
        follow_redirects=False,
    )
    pending = parse_qs(urlparse(r.headers["location"]).query)["p"][0]
    assert client.get(f"/api/mcp/pending/{pending}", headers=login(client, sub)).json()["client_name"] == "Claude"
    url = client.post("/api/mcp/consent", headers=login(client, sub), json={"pending_id": pending, "approve": True}).json()[
        "redirect_url"
    ]
    code = parse_qs(urlparse(url).query)["code"][0]
    tok = client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": cid,
            "code": code,
            "redirect_uri": redirect,
            "code_verifier": verifier,
        },
    )
    assert tok.status_code == 200, tok.text
    return cid, tok.json()


def rpc(client, token, method, params=None, id_=1):
    return client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}},
    )


def call(client, token, tool, args=None):
    r = rpc(client, token, "tools/call", {"name": tool, "arguments": args or {}})
    assert r.status_code == 200, r.text
    return r.json()["result"]
