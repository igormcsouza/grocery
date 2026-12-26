from urllib.parse import parse_qs, urlparse

from app.oauth import service as mcp_oauth
from tests.helpers import REDIRECT, connect, login, pkce, rpc

GOOGLE = "https://oauth-redirect{env}.googleusercontent.com/{kind}/user_bound_custom-mcp-" + "a1b2c3d4e5f6a1b2c3d4e5f6"


# -- OAuth routes -----------------------------------------------------------------------------------------------------
def test_authorize_and_token_errors(client):
    cid = client.post("/oauth/register", json={"client_name": "c", "redirect_uris": [REDIRECT]}).json()["client_id"]
    _, challenge = pkce()
    base = {
        "client_id": cid,
        "redirect_uri": REDIRECT,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "s",
        "scope": mcp_oauth.SCOPE,
    }
    get = lambda **kw: client.get("/oauth/authorize", params={**base, "response_type": "code", **kw}, follow_redirects=False)  # noqa: E731
    assert get(redirect_uri="https://evil.example/cb").status_code == 400
    r = get(response_type="token")
    assert r.status_code == 302 and "unsupported_response_type" in r.headers["location"]
    r = get(state="")
    assert r.status_code == 302 and "state is required" in r.headers["location"].replace("+", " ")
    r = get(code_challenge_method="plain")
    assert r.status_code == 302 and "S256" in r.headers["location"]
    assert client.post("/oauth/token", json={"grant_type": "refresh_token"}).status_code == 400  # not form encoded
    assert client.post("/oauth/token", data={"grant_type": "authorization_code", "client_id": "nope"}).status_code == 401
    assert client.post("/oauth/token", data={"grant_type": "authorization_code", "client_id": cid}).status_code == 400
    assert client.post("/oauth/token", data={"grant_type": "refresh_token", "client_id": cid}).status_code == 400
    H = login(client)
    assert client.get("/api/mcp/pending/nope", headers=H).status_code == 404
    assert client.post("/api/mcp/consent", headers=H, json={"pending_id": "nope", "approve": True}).status_code == 404


def test_consent_denied(client):
    cid = client.post("/oauth/register", json={"client_name": "c", "redirect_uris": [REDIRECT]}).json()["client_id"]
    _, challenge = pkce()
    r = client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": cid,
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "s",
            "scope": mcp_oauth.SCOPE,
        },
        follow_redirects=False,
    )

    pending = parse_qs(urlparse(r.headers["location"]).query)["p"][0]
    url = client.post("/api/mcp/consent", headers=login(client), json={"pending_id": pending, "approve": False}).json()[
        "redirect_url"
    ]
    assert "error=access_denied" in url


def test_loopback_callbacks_for_native_clients_are_exact(client):
    ok = ["http://localhost:8765/callback", "http://127.0.0.1:41234/oauth/callback", "http://[::1]:9999/callback"]
    bad = [
        "http://localhost/callback",
        "http://localhost:8765/other",
        "https://localhost:8765/callback",
        "http://localhost:8765/callback?x=1",
        "http://evil.example:8765/callback",
        "http://localhost.evil.example:8765/callback",
        "http://localhost:8765/callback/../x",
        "http://localhost:99999999/callback",
    ]
    for uri in ok:
        assert client.post("/oauth/register", json={"client_name": "Gemini CLI", "redirect_uris": [uri]}).status_code == 201, uri
    for uri in bad:
        assert client.post("/oauth/register", json={"client_name": "x", "redirect_uris": [uri]}).status_code == 400, uri


def test_gemini_registers_its_six_google_hosted_redirects(client):
    uris = [GOOGLE.format(env=env, kind=kind) for env in ("", "-sandbox", "-test") for kind in "ra"]
    assert client.post("/oauth/register", json={"client_name": "Gemini", "redirect_uris": uris}).status_code == 201
    base = "user_bound_custom-mcp-a1b2c3d4e5f6a1b2c3d4e5f6"
    for bad in (
        f"https://oauth-redirect.googleusercontent.com.evil.example/r/{base}",
        f"https://evil.example/https://oauth-redirect.googleusercontent.com/r/{base}",
        f"https://oauth-redirect.googleusercontent.com/r/{base}/../x",
        f"https://oauth-redirect.googleusercontent.com/r/{base}?a=b",
        "https://oauth-redirect.googleusercontent.com/r/other",
        f"http://oauth-redirect.googleusercontent.com/r/{base}",
        f"https://oauth-redirect-prod.googleusercontent.com/r/{base}",
        f"https://oauth-redirect.googleusercontent.com/x/{base}",
    ):
        assert client.post("/oauth/register", json={"client_name": "x", "redirect_uris": [bad]}).status_code == 400, bad
    assert (
        client.post("/oauth/register", json={"client_name": "x", "redirect_uris": [uris[0]] * 7}).status_code == 400
    )  # at most six


def test_oauth_edge_cases(client):
    redirect = "https://claude.ai/api/mcp/auth_callback"
    assert (
        client.post("/oauth/register", json={"client_name": "x", "redirect_uris": ["https://evil.example/cb"]}).status_code == 400
    )
    assert (
        client.post(
            "/oauth/register", json={"client_name": "x", "redirect_uris": ["https://chatgpt.com/connector/oauth/abc_DEF-1"]}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/oauth/register", json={"client_name": "x", "redirect_uris": ["https://chatgpt.com/connector/oauth/a/b"]}
        ).status_code
        == 400
    )
    assert client.post("/oauth/register", content="nope").status_code == 400
    assert client.post("/oauth/register", json={"redirect_uris": [redirect]}).status_code == 400
    cid, tok = connect(client)
    refreshed = client.post(
        "/oauth/token", data={"grant_type": "refresh_token", "client_id": cid, "refresh_token": tok["refresh_token"]}
    )
    assert refreshed.status_code == 200
    replay = client.post(
        "/oauth/token", data={"grant_type": "refresh_token", "client_id": cid, "refresh_token": tok["refresh_token"]}
    )
    assert replay.status_code == 400  # a reused refresh token revokes the whole grant
    assert rpc(client, refreshed.json()["access_token"], "tools/list").status_code == 401
    assert client.post("/oauth/token", data={"grant_type": "password", "client_id": cid}).status_code == 400
    assert client.post("/oauth/token", data={"grant_type": "refresh_token"}).status_code == 401
    assert client.get("/oauth/authorize", params={"client_id": "nope"}).status_code == 400


def test_connections_listing_and_revocation(client):
    cid, tok = connect(client)
    H = login(client)
    conns = client.get("/api/mcp/connections", headers=H).json()
    assert len(conns) == 1 and conns[0]["name"] == "Claude"
    assert client.delete(f"/api/mcp/connections/{conns[0]['id']}", headers=H).status_code == 204
    assert rpc(client, tok["access_token"], "tools/list").status_code == 401
    assert client.get("/api/mcp/connections", headers=H).json() == []
