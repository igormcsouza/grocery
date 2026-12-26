from app.receipts import client as receipt_client
from tests.helpers import login
from tests.receipts.samples import GOOD, KEY, PAGE


def test_receipt_listing_and_not_bought_over_http(client):
    H = login(client)
    lines = [{"description": "PAO", "quantity": "1", "unit": "UN", "unit_price": 100, "total": 100}]
    client.post("/api/receipts/lines", headers=H, json={"lines": lines, "total": 100, "key": "rk"})
    assert [r["key"] for r in client.get("/api/receipts", headers=H).json()] == ["rk"]
    it = client.post("/api/items", headers=H, json={"operation_id": "x", "items": [{"name": "pão"}]}).json()[0]["id"]
    client.post("/api/receipts/rk/review", headers=H, json={"alias_map": {"PAO": "pão"}})
    first = client.post("/api/trips/close", headers=H, json={"receipt_key": "rk"}).json()
    assert first["status"] == "needs_review" and first["unticked_on_receipt"] == [it]
    second = client.post("/api/trips/close", headers=H, json={"receipt_key": "rk", "not_bought_item_ids": [it]}).json()
    assert second["status"] == "needs_leftover_decision"


def test_receipt_qr_import(client, monkeypatch):
    H = login(client)
    monkeypatch.setattr(receipt_client, "fetch", lambda url: PAGE)
    r = client.post("/api/receipts/qr", headers=H, json={"url": GOOD}).json()
    assert r["key"] == KEY and r["total"] == 1748 and r["warnings"] == []
    monkeypatch.setattr(receipt_client, "fetch", lambda url: (_ for _ in ()).throw(AssertionError("must not refetch")))
    assert client.post("/api/receipts/qr", headers=H, json={"url": GOOD}).json()["duplicate"] is True
    assert client.post("/api/receipts/qr", headers=H, json={"url": "https://evil.example/x"}).status_code == 400
