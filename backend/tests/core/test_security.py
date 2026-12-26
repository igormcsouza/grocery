import pytest
from fastapi.testclient import TestClient

from app.core import security as auth


# -- auth configuration ----------------------------------------------------------------------------------------------
def test_signing_key_from_jwks_and_unconfigured(table, monkeypatch):
    class FakeKey:
        key = "KEY"

    class FakeClient:
        def get_signing_key_from_jwt(self, token):
            return FakeKey()

    monkeypatch.setenv("JWKS_URL", "https://issuer.example/jwks.json")
    from app.core import config as settings

    settings.get_settings.cache_clear()
    auth._jwks_client.cache_clear()
    monkeypatch.setattr(auth.jwt, "PyJWKClient", lambda url: FakeClient())
    assert auth._signing_key("t") == "KEY"
    monkeypatch.delenv("JWKS_URL")
    monkeypatch.setenv("ENV", "aws")
    settings.get_settings.cache_clear()
    with pytest.raises(auth.Unavailable) as e:
        auth._signing_key("t")
    assert e.value.status == 503
    settings.get_settings.cache_clear()


def test_unconfigured_signin_answers_503(table, monkeypatch):
    from app.core import config as settings
    from app.main import create_app

    monkeypatch.setenv("ENV", "aws")
    settings.get_settings.cache_clear()
    with TestClient(create_app()) as c:
        assert c.get("/api/list", headers={"Authorization": "Bearer x"}).status_code == 503
        assert c.post("/api/dev/token").status_code == 404  # dev tokens never exist outside local
    settings.get_settings.cache_clear()


def test_auth_required_and_invalid(client):
    assert client.get("/api/list").status_code == 401
    assert client.get("/api/list", headers={"Authorization": "Bearer junk"}).status_code == 401
