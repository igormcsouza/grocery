from tests.helpers import login


def test_section_order_endpoints(client):
    from app.items import constants as domain

    H = login(client)
    assert client.get("/api/sections", headers=H).json() == domain.SECTIONS
    order = ["limpeza", *[x for x in domain.SECTIONS if x != "limpeza"]]
    assert client.put("/api/sections", headers=H, json={"order": order}).json() == order
    assert client.get("/api/sections", headers=H).json() == order


def test_list_flow_over_http(client):
    H = login(client)
    added = client.post(
        "/api/items", headers=H, json={"operation_id": "o1", "items": [{"name": "café", "unit_price": 1000, "quantity": 2}]}
    ).json()
    iid = added[0]["id"]
    assert (
        client.post("/api/items/check", headers=H, json={"changes": [{"id": iid, "checked": True}]}).json()[0]["status"] == "ok"
    )
    lst = client.get("/api/list", headers=H).json()
    assert lst["totals"]["in_cart"] == 2000 and lst["remaining"] == []
    client.patch("/api/items", headers=H, json={"updates": [{"id": iid, "quantity": 1}]})
    assert client.get("/api/list", headers=H).json()["totals"]["in_cart"] == 1000
    assert client.post("/api/items/remove", headers=H, json={"ids": [iid]}).json() == [iid]
    assert (
        client.post("/api/items/check", headers=H, json={"changes": [{"id": iid, "checked": True}]}).json()[0]["status"]
        == "conflict"
    )
    assert (
        client.post("/api/items", headers=H, json={"operation_id": "o2", "items": [{"name": "x", "unit": "dúzia"}]}).status_code
        == 400
    )
    assert client.patch("/api/items", headers=H, json={"updates": [{"id": "nope", "quantity": 1}]}).status_code == 404
