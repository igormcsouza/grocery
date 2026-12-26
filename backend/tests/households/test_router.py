from tests.helpers import login


def test_web_household_and_forgot_endpoints(client):
    H = login(client)
    assert client.get("/api/household", headers=H).json() == {"members": 1}
    assert client.post("/api/trips/nope/forgot", headers=H, json={"items": []}).status_code == 404
    client.post("/api/trips/close", headers=H, json={"keep_all": True})
    (trip,) = client.get("/api/trips", headers=H).json()
    assert client.post(f"/api/trips/{trip['id']}/forgot", headers=H, json={"items": ["sal"]}).json()["added"] == ["sal"]


def test_each_user_sees_only_their_household(client):
    A, B = login(client, "alice"), login(client, "bob")
    client.post("/api/items", headers=A, json={"operation_id": "o", "items": [{"name": "café"}]})
    assert client.get("/api/list", headers=B).json()["sections"] == []
    code = client.post("/api/household/invite", headers=A).json()["code"]
    assert client.post("/api/household/join", headers=B, json={"code": code}).status_code == 200
    assert client.get("/api/list", headers=B).json()["sections"][0]["items"][0]["name"] == "café"
