from tests.helpers import login


def test_misc_endpoints(client):
    H = login(client)
    assert (
        client.post(
            "/api/prices/quote",
            headers=H,
            json={"name": "leite", "unit": "L", "unit_price": 500, "source_url": "https://x.example"},
        ).status_code
        == 200
    )
    r = client.post(
        "/api/receipts/lines",
        headers=H,
        json={"lines": [{"description": "PAO", "quantity": "1", "unit": "UN", "unit_price": 100, "total": 100}], "total": 100},
    ).json()
    assert (
        client.post(f"/api/receipts/{r['key']}/review", headers=H, json={"alias_map": {"PAO": "pão"}}).json()["unmatched_lines"]
        == []
    )
    assert (
        client.post("/api/trips/close", headers=H, json={"receipt_key": r["key"], "keep_all": True, "market": "m"}).json()[
            "status"
        ]
        == "closed"
    )
    assert client.get("/api/spending", headers=H, params={"start": "2000-01-01", "end": "2999-01-01"}).json()["trips"] == 1
    assert client.put("/api/sections", headers=H, json={"order": ["outros"]}).status_code == 400
    p = client.post("/api/items", headers=H, json={"operation_id": "o", "items": [{"name": "pão"}]}).json()
    assert client.post(f"/api/suggestions/{p[0].get('product_id', 'x')}/dismiss", headers=H).status_code == 204
    assert client.post("/api/suggestions/nope/confirm", headers=H, json={"operation_id": "z"}).status_code == 404


def test_delete_endpoints_and_reset_over_http(client):
    H = login(client)
    lines = [{"description": "PAO", "quantity": "1", "unit": "UN", "unit_price": 100, "total": 100}]
    r = client.post("/api/receipts/lines", headers=H, json={"lines": lines, "total": 100}).json()
    assert client.delete(f"/api/receipts/{r['key']}", headers=H).json() == {"deleted": 1}
    r = client.post("/api/receipts/lines", headers=H, json={"lines": lines, "total": 100}).json()
    client.post("/api/trips/close", headers=H, json={"receipt_key": r["key"], "keep_all": True})
    (trip,) = client.get("/api/trips", headers=H).json()
    assert client.delete(f"/api/receipts/{r['key']}", headers=H).status_code == 409
    assert client.delete(f"/api/trips/{trip['id']}", headers=H).status_code == 200
    assert client.delete(f"/api/trips/{trip['id']}", headers=H).status_code == 404
    assert client.post("/api/household/reset", headers=H, json={"confirm": "nope"}).status_code == 400
    assert client.post("/api/household/reset", headers=H, json={"confirm": "APAGAR TUDO"}).status_code == 200
