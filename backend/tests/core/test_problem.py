import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import Conflict, Invalid, NotFound, Unauthorized, Unavailable
from tests.helpers import login

PROBLEM = "application/problem+json"


def test_domain_errors_are_problem_json(client):
    H = login(client)
    r = client.patch("/api/items", headers=H, json={"updates": [{"id": "nope", "quantity": 1}]})
    assert r.status_code == 404 and r.headers["content-type"] == PROBLEM
    assert r.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "item not found",
        "instance": "/api/items",
    }
    r = client.post("/api/items", headers=H, json={"operation_id": "o", "items": [{"name": "x", "unit": "dúzia"}]})
    assert r.status_code == 400 and r.json()["title"] == "Bad Request" and "unit must be one of" in r.json()["detail"]


def test_status_follows_the_exception_class():
    assert [e.status for e in (Invalid(), Unauthorized(), NotFound(), Conflict(), Unavailable())] == [400, 401, 404, 409, 503]


def test_unauthorized_carries_the_bearer_challenge(client):
    r = client.get("/api/list")
    assert r.status_code == 401 and r.headers["content-type"] == PROBLEM and r.headers["www-authenticate"] == "Bearer"
    assert r.json()["detail"] == "missing token"


def test_validation_errors_are_problem_json_without_echoing_input(client):
    r = client.post("/api/items", headers=login(client), json={"operation_id": "o", "items": [{"quantity": "SECRET"}]})
    body = r.json()
    assert r.status_code == 422 and r.headers["content-type"] == PROBLEM
    assert body["detail"] == "Request validation failed" and body["instance"] == "/api/items"
    assert body["errors"] == [{"loc": ["body", "items", "0", "name"], "msg": "Field required"}]
    assert "SECRET" not in r.text


def test_unknown_routes_and_methods_are_problem_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.headers["content-type"] == PROBLEM and r.json()["detail"] == "Not Found"
    assert client.delete("/api/list").status_code == 405


def test_unexpected_failures_do_not_leak(table):
    from app.main import create_app

    app = create_app()

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internals")

    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500 and r.headers["content-type"] == PROBLEM
    assert r.json()["detail"] == "Internal server error" and "secret" not in r.text


def test_oauth_endpoints_keep_the_rfc_6749_error_shape(client):
    r = client.post("/oauth/token", data={"grant_type": "password", "client_id": "x"})
    assert r.headers["content-type"].startswith("application/json") and set(r.json()) == {"error", "error_description"}


@pytest.mark.parametrize("env,status", [("local", 200), ("aws", 404)])
def test_api_docs_exist_only_in_local_dev(table, monkeypatch, env, status):
    from app.core import config
    from app.main import create_app

    monkeypatch.setenv("ENV", env)
    config.get_settings.cache_clear()
    try:
        c = TestClient(create_app())
        assert [c.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [status] * 3
        assert c.get("/healthz").status_code == 200 and c.get("/api/health").status_code == 200
    finally:
        config.get_settings.cache_clear()
