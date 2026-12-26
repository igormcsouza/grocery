"""The finance app connection (ADR-026): a known client with a read-only scope, one grant per household."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.security import HTTPAuthorizationCredentials

from app.core import config
from app.core.exceptions import Unauthorized
from app.households import service as households
from app.households.dependencies import get_store, household_of
from app.oauth import dependencies
from app.oauth.constants import ALREADY_CONNECTED, FINANCE_APP_ID, SCOPE, SPENDING_SCOPE
from app.oauth.dependencies import get_oauth, spending_household
from app.oauth.exceptions import OAuthError
from tests.helpers import call, connect, login, pkce, rpc

CALLBACK = "https://api.finance.test/grocery/callback"


@pytest.fixture(autouse=True)
def finance_app(table, monkeypatch):
    monkeypatch.setenv("FINANCE_APP_REDIRECT_URI", CALLBACK)
    config.get_settings.cache_clear()
    dependencies.get_oauth.cache_clear()


def authorize(client, **over):
    params = {
        "response_type": "code",
        "client_id": FINANCE_APP_ID,
        "redirect_uri": CALLBACK,
        "code_challenge": pkce()[1],
        "code_challenge_method": "S256",
        "state": "s",
        "scope": SPENDING_SCOPE,
        **over,
    }
    return client.get("/oauth/authorize", params={k: v for k, v in params.items() if v is not None}, follow_redirects=False)


def query(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def pending_id(client):
    return query(authorize(client).headers["location"])["p"]


def decide(client, sub, pid, approve=True):
    return client.post("/api/mcp/consent", headers=login(client, sub), json={"pending_id": pid, "approve": approve})


def approved_code(client, sub="alex"):
    r = decide(client, sub, pending_id(client))
    assert r.status_code == 200, r.text
    assert r.json()["redirect_url"].startswith(CALLBACK + "?")
    return query(r.json()["redirect_url"])["code"]


def exchange(client, code, **over):
    data = {
        "grant_type": "authorization_code",
        "client_id": FINANCE_APP_ID,
        "code": code,
        "redirect_uri": CALLBACK,
        "code_verifier": pkce()[0],
        **over,
    }
    return client.post("/oauth/token", data=data)


def refresh(client, token):
    return client.post("/oauth/token", data={"grant_type": "refresh_token", "client_id": FINANCE_APP_ID, "refresh_token": token})


def link(client, sub="alex"):
    r = exchange(client, approved_code(client, sub))
    assert r.status_code == 200, r.text
    return r.json()


def household(token):
    return spending_household(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))


def join(client, sub, host):
    code = client.post("/api/household/invite", headers=login(client, host)).json()["code"]
    assert client.post("/api/household/join", headers=login(client, sub), json={"code": code}).status_code == 200


def connections(client, sub="alex"):
    return client.get("/api/mcp/connections", headers=login(client, sub)).json()


def test_consent_grants_only_the_spending_scope_for_the_approvers_household(client):
    pid = pending_id(client)
    shown = client.get(f"/api/mcp/pending/{pid}", headers=login(client)).json()
    assert shown == {"client_name": "App de finanças", "scope": SPENDING_SCOPE, "already_connected": False}
    tok = exchange(client, query(decide(client, "alex", pid).json()["redirect_url"])["code"]).json()
    assert tok["scope"] == SPENDING_SCOPE
    assert household(tok["access_token"]).id == household_of("alex").id
    [conn] = connections(client)
    assert (conn["name"], conn["scope"]) == ("App de finanças", SPENDING_SCOPE)
    renewed = refresh(client, tok["refresh_token"]).json()
    assert renewed["scope"] == SPENDING_SCOPE and household(renewed["access_token"])


def test_scope_may_be_left_out_and_is_never_anything_else(client):
    assert "/connect/?p=" in authorize(client, scope=None).headers["location"]
    for scope in (SCOPE, f"{SPENDING_SCOPE} {SCOPE}"):
        assert query(authorize(client, scope=scope).headers["location"])["error"] == "invalid_scope"
    assert query(authorize(client, code_challenge_method="plain").headers["location"])["error"] == "invalid_request"
    assert query(authorize(client, code_challenge=None).headers["location"])["error"] == "invalid_request"


def test_a_registered_client_can_get_neither_the_spending_scope_nor_the_finance_app_callback(client):
    r = client.post("/oauth/register", json={"client_name": "App de finanças", "redirect_uris": [CALLBACK]})
    assert r.status_code == 400
    claude = "https://claude.ai/api/mcp/auth_callback"
    cid = client.post("/oauth/register", json={"client_name": "x", "redirect_uris": [claude]}).json()["client_id"]
    r = authorize(client, client_id=cid, redirect_uri=claude)
    assert query(r.headers["location"])["error"] == "invalid_scope"
    assert "scopes_supported" in (meta := client.get("/.well-known/oauth-authorization-server").json())
    assert meta["scopes_supported"] == [SCOPE]  # chat clients ask for everything advertised


@pytest.mark.parametrize(
    "uri", [CALLBACK + "/", CALLBACK + "?x=1", CALLBACK.upper(), "finance-app://grocery", "https://evil.example/grocery/callback"]
)
def test_the_redirect_uri_is_exact(client, uri):
    r = authorize(client, redirect_uri=uri)
    assert r.status_code == 400 and "location" not in r.headers


@pytest.mark.parametrize(
    "configured",
    ["", "finance-app://callback", "http://api.finance.test/cb", "https://u@evil.example/cb", "https://a.test/cb?x=1"],
)
def test_without_a_proper_https_callback_the_client_does_not_exist(client, monkeypatch, configured):
    monkeypatch.setenv("FINANCE_APP_REDIRECT_URI", configured)
    config.get_settings.cache_clear()
    dependencies.get_oauth.cache_clear()
    assert authorize(client, redirect_uri=configured or CALLBACK).status_code == 400
    assert exchange(client, "x").status_code == 401


def test_a_spending_token_opens_nothing_else(client):
    token = link(client)["access_token"]
    bearer = {"Authorization": f"Bearer {token}"}
    assert rpc(client, token, "tools/list").status_code == 401
    assert client.get("/mcp", headers=bearer).status_code == 401
    for path in ("/api/list", "/api/trips", "/api/receipts", "/api/spending?start=2026-01-01&end=2026-12-31"):
        assert client.get(path, headers=bearer).status_code == 401, path
    assert client.get("/api/mcp/connections", headers=bearer).status_code == 401
    assert client.post("/api/household/invite", headers=bearer).status_code == 401


def test_other_tokens_do_not_open_the_spending_door(client):
    _, chat = connect(client)
    for token in (chat["access_token"], login(client)["Authorization"].split()[1], "nope"):
        with pytest.raises(Unauthorized):
            household(token)
    with pytest.raises(Unauthorized):
        spending_household(None)
    refreshed = link(client)["refresh_token"]
    with pytest.raises(OAuthError):
        get_oauth().verify(refreshed, SPENDING_SCOPE)


def test_revoking_makes_the_token_and_refresh_fail_and_frees_the_household(client):
    tok = link(client)
    [conn] = connections(client)
    assert client.delete(f"/api/mcp/connections/{conn['id']}", headers=login(client)).status_code == 204
    assert refresh(client, tok["refresh_token"]).json()["error"] == "invalid_grant"
    with pytest.raises(Unauthorized):
        household(tok["access_token"])
    assert connections(client) == []
    assert link(client)


def revoke(client, token, client_id=FINANCE_APP_ID, **extra):
    return client.post("/oauth/revoke", data={"token": token, "client_id": client_id, **extra})


@pytest.mark.parametrize("kind", ["access_token", "refresh_token"])
def test_the_client_revokes_its_grant_with_either_token_and_frees_the_household(client, kind):
    tok = link(client)
    r = revoke(client, tok[kind], token_type_hint="access_token")  # a wrong hint changes nothing
    assert r.status_code == 200 and r.content == b"" and r.headers["cache-control"] == "no-store"
    assert refresh(client, tok["refresh_token"]).json()["error"] == "invalid_grant"
    with pytest.raises(Unauthorized):
        household(tok["access_token"])
    assert get_oauth().spending_link(household_of("alex").id) is None
    assert connections(client) == []
    assert revoke(client, tok[kind]).status_code == 200  # again: nothing left to do
    assert link(client)


def test_a_rotated_refresh_token_still_revokes_the_grant(client):
    tok = link(client)
    renewed = refresh(client, tok["refresh_token"]).json()
    assert revoke(client, tok["refresh_token"]).status_code == 200
    assert refresh(client, renewed["refresh_token"]).status_code == 400


def test_unknown_tokens_and_other_clients_tokens_revoke_nothing(client):
    tok = link(client)
    cid, chat = connect(client)
    assert revoke(client, "nope").status_code == 200
    for kind in ("access_token", "refresh_token"):
        r = revoke(client, tok[kind], client_id=cid)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"
        assert revoke(client, chat[kind]).json()["error"] == "invalid_grant"
    assert household(tok["access_token"])
    assert rpc(client, chat["access_token"], "tools/list").status_code == 200
    assert revoke(client, chat["access_token"], client_id=cid).status_code == 200  # chat clients can use it too
    assert rpc(client, chat["access_token"], "tools/list").status_code == 401


def test_a_bad_revocation_request_is_refused(client):
    token = link(client)["access_token"]
    assert client.post("/oauth/revoke", json={"token": token, "client_id": FINANCE_APP_ID}).json()["error"] == "invalid_request"
    assert client.post("/oauth/revoke", data={"token": token}).status_code == 401
    assert revoke(client, token, client_id="nope").status_code == 401
    assert client.post("/oauth/revoke", data={"client_id": FINANCE_APP_ID}).json()["error"] == "invalid_request"
    assert household(token)


def test_the_revocation_endpoint_is_advertised(client):
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["revocation_endpoint"].endswith("/oauth/revoke")
    assert meta["revocation_endpoint_auth_methods_supported"] == ["none"]
    assert meta["scopes_supported"] == [SCOPE]


def test_reusing_a_refresh_token_or_a_code_revokes_the_grant(client):
    code = approved_code(client)
    tok = exchange(client, code).json()
    renewed = refresh(client, tok["refresh_token"]).json()
    assert refresh(client, tok["refresh_token"]).status_code == 400
    assert refresh(client, renewed["refresh_token"]).status_code == 400
    code = approved_code(client)  # the household is free again
    tok = exchange(client, code).json()
    assert exchange(client, code).status_code == 400
    assert refresh(client, tok["refresh_token"]).status_code == 400


def test_one_grant_per_household_even_for_another_member(client):
    join(client, "alice", "alex")
    link(client, "alex")
    pid = pending_id(client)
    shown = client.get(f"/api/mcp/pending/{pid}", headers=login(client, "alice")).json()
    assert shown["already_connected"] is True
    r = decide(client, "alice", pid)
    assert r.status_code == 409 and r.json()["detail"] == ALREADY_CONNECTED
    back = query(decide(client, "alice", pid, approve=False).json()["redirect_url"])
    assert back == {"error": "access_denied", "error_description": ALREADY_CONNECTED, "state": "s"}
    # another household is unaffected
    assert link(client, "stranger")


def test_two_approvals_racing_give_only_one_grant(client):
    first, second = approved_code(client), approved_code(client)
    assert exchange(client, first).status_code == 200
    late = exchange(client, second).json()
    assert late == {"error": "invalid_grant", "error_description": ALREADY_CONNECTED}
    assert len(connections(client)) == 1


def test_losing_the_write_race_fails_the_exchange(client):
    first, second = approved_code(client), approved_code(client)
    assert exchange(client, first).status_code == 200
    get_oauth().spending_link = lambda hid: None  # both looked before either wrote
    original = get_oauth()._get
    get_oauth()._get = lambda pk, sk="META": None if pk.startswith("MCPLINK#") else original(pk, sk)
    assert exchange(client, second).json()["error"] == "invalid_grant"


def test_a_revocation_racing_a_refresh_wins(client):
    tok = link(client)
    [conn] = connections(client)
    store = get_oauth()
    consume = store._consume

    def revoke_in_between(pk):
        ok = consume(pk)
        store.revoke("alex", conn["id"])
        return ok

    store._consume = revoke_in_between
    assert refresh(client, tok["refresh_token"]).status_code == 400
    store._consume = consume
    assert connections(client) == []


def test_any_member_sees_and_revokes_the_household_grant_but_strangers_do_not(client):
    join(client, "alice", "alex")
    tok = link(client, "alex")
    [conn] = connections(client, "alice")
    assert conn["scope"] == SPENDING_SCOPE
    assert connections(client, "stranger") == []
    client.delete(f"/api/mcp/connections/{conn['id']}", headers=login(client, "stranger"))
    assert household(tok["access_token"])
    client.delete(f"/api/mcp/connections/{conn['id']}", headers=login(client, "alice"))
    assert refresh(client, tok["refresh_token"]).status_code == 400


def test_joining_another_household_disconnects_for_good(client):
    tok = link(client, "alice")
    old = household_of("alice").id
    join(client, "alice", "alex")
    with pytest.raises(Unauthorized):
        household(tok["access_token"])
    assert refresh(client, tok["refresh_token"]).status_code == 400
    assert connections(client, "alice") == []  # not carried into the new household
    store = get_store()  # even if the old household were rejoined, the grant stays revoked
    households.join(store, "alice", households.invite(store.household(old)))
    assert refresh(client, tok["refresh_token"]).status_code == 400


def test_refresh_alone_notices_the_household_change_and_the_old_household_is_free(client):
    join(client, "bob", "alice")
    tok = link(client, "alice")
    join(client, "alice", "alex")
    assert connections(client, "bob") == []
    assert refresh(client, tok["refresh_token"]).status_code == 400
    assert link(client, "bob")


def test_moving_between_approval_and_exchange_gives_nothing(client):
    code = approved_code(client, "alice")
    join(client, "alice", "alex")
    assert exchange(client, code).status_code == 400
    assert connections(client, "alice") == []


def test_an_expired_grant_frees_the_household(client, monkeypatch):
    link(client)
    from app.oauth import service

    later = service.now() + service.REFRESH_TTL + 1
    monkeypatch.setattr(service, "now", lambda: later)
    assert get_oauth().spending_link(household_of("alex").id) is None
    assert link(client)


def test_approving_without_a_household_is_refused(client):
    pid = pending_id(client)
    with pytest.raises(OAuthError):
        get_oauth().approve(pid, "never-signed-in")


# -- the endpoint the grant opens (ADR-027) ------------------------------------------------------------------------------
def monthly(client, token, query="month=2026-12"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.get(f"/connected/spending/monthly?{query}", headers=headers)


def test_the_spending_token_reads_the_months_totals_and_nothing_more(client):
    web = login(client)
    r = client.post("/api/trips/close", headers=web, json={"total_paid": 1000})
    assert r.json()["ask_payment"]
    trip, day = r.json()["trip"]["id"], r.json()["trip"]["purchased_on"]
    assert client.put(f"/api/trips/{trip}/payment", headers=web, json={"paid_credit": 300}).json()["paid_cash"] == 700
    token = link(client)["access_token"]
    r = monthly(client, token, f"month={day[:7]}")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body.pop("updated_at").endswith("Z")
    assert body == {
        "month": day[:7], "total_paid": 1000, "paid_cash": 700, "paid_credit": 300, "trips": 1,
        "trips_without_total": 0, "last_purchase_on": day, "spending_version": 2,
    }  # fmt: skip
    ranged = monthly(client, token, f"from={day[:7]}&to={day[:7]}").json()
    assert ranged["from"] == day[:7] and ranged["months"][0]["total_paid"] == 1000 and ranged["spending_version"] == 2


def test_the_spending_token_reads_the_open_list_forecast_and_nothing_more(client):
    web = login(client)
    add = client.post(
        "/api/items", headers=web, json={"operation_id": "o1", "items": [{"name": "arroz", "unit_price": 700}, {"name": "pão"}]}
    )
    assert add.status_code == 200, add.text
    token = link(client)["access_token"]
    r = client.get("/connected/spending/forecast", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body.pop("updated_at").endswith("Z")
    assert body == {"estimate": 700, "items": 2, "items_without_price": 1, "spending_version": 2}
    assert client.get("/api/list", headers={"Authorization": f"Bearer {token}"}).status_code == 401  # nothing else opens
    other = client.get("/connected/spending/forecast", headers={"Authorization": f"Bearer {link(client, 'bob')['access_token']}"})
    assert other.json()["items"] == 0  # another household's list is not counted
    assert client.get("/connected/spending/forecast").status_code == 401


def test_another_households_trips_are_not_counted(client):
    client.post("/api/trips/close", headers=login(client, "bob"), json={"total_paid": 999})
    token = link(client, "alex")["access_token"]
    assert monthly(client, token).json()["total_paid"] == 0


@pytest.mark.parametrize(
    "query",
    ["", "month=2026-13", "month=2026-1", "month=2026-12-01", "month=nope", "from=2026-01", "to=2026-01",
     "month=2026-01&from=2026-01&to=2026-02", "month=2026-01&to=2026-02", "from=2026-02&to=2026-01", "from=2000-01&to=2026-01"],
)  # fmt: skip
def test_a_bad_month_is_a_422_problem(client, query):
    r = monthly(client, link(client)["access_token"], query)
    assert r.status_code == 422 and r.headers["content-type"] == "application/problem+json", r.text


def test_only_a_live_spending_token_opens_the_endpoint(client):
    _, chat = connect(client)
    for token in (None, "nope", chat["access_token"], login(client)["Authorization"].split()[1]):
        r = monthly(client, token)
        assert r.status_code == 401 and r.headers["content-type"] == "application/problem+json"
    token = link(client)["access_token"]
    [conn] = [c for c in connections(client) if c["scope"] == SPENDING_SCOPE]
    client.delete(f"/api/mcp/connections/{conn['id']}", headers=login(client))
    assert monthly(client, token).status_code == 401


def test_the_chat_tools_ask_and_save_how_it_was_paid(client):
    _, chat = connect(client)
    token = chat["access_token"]
    init = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
    assert "Como pagou? Débito/Pix ou crédito?" in rpc(client, token, "initialize", init).json()["result"]["instructions"]
    tools = {t["name"]: t for t in rpc(client, token, "tools/list").json()["result"]["tools"]}
    assert "Como pagou?" in tools["close_trip"]["description"] and "set_trip_payment" in tools
    closed = call(client, token, "close_trip", {"total_paid": 800})["structuredContent"]
    assert closed["ask_payment"]
    saved = call(client, token, "set_trip_payment", {"trip_id": closed["trip"]["id"], "paid_credit": 800})
    assert saved["structuredContent"]["paid_cash"] == 0
    assert call(client, token, "set_trip_payment", {"trip_id": "nope", "paid_credit": 0})["isError"]
