import asyncio

import pytest

from tests.helpers import call, connect, login, rpc


# -- MCP tools --------------------------------------------------------------------------------------------------------
def test_household_requires_a_token_outside_local_dev(table, monkeypatch):
    from fastmcp.exceptions import ToolError

    from app.core import config as settings
    from app.mcp import server as mcp_server

    monkeypatch.setattr(mcp_server, "get_access_token", lambda: None)
    monkeypatch.setenv("ENV", "aws")
    settings.get_settings.cache_clear()
    with pytest.raises(ToolError):
        mcp_server._household()
    monkeypatch.setenv("ENV", "local")
    settings.get_settings.cache_clear()
    assert mcp_server._household().pk.startswith("HOUSEHOLD#")  # local dev: one fixed dev user
    settings.get_settings.cache_clear()


def test_dismiss_suggestion_tool_and_checklist_empty(client):
    _, tok = connect(client)
    token = tok["access_token"]
    added = rpc(
        client, token, "tools/call", {"name": "add_items", "arguments": {"operation_id": "d1", "items": [{"name": "café"}]}}
    ).json()["result"]["structuredContent"]["result"]
    pid = added[0]["product_id"]
    r = rpc(client, token, "tools/call", {"name": "dismiss_suggestion", "arguments": {"product_id": pid}}).json()["result"]
    assert r["structuredContent"]["result"] == "ok"
    iid = added[0]["id"]
    rpc(client, token, "tools/call", {"name": "remove_items", "arguments": {"ids": [iid]}})
    text = rpc(client, token, "tools/call", {"name": "show_checklist", "arguments": {}}).json()["result"]["structuredContent"][
        "text"
    ]
    assert text == "Lista vazia"
    assert asyncio.run(_verify_none(token + "x")) is None
    assert client.get("/mcp", headers={"Authorization": f"Bearer {token}"}).status_code in (200, 400, 404, 405, 406)


async def _verify_none(token):
    from app.mcp.server import Verifier

    return await Verifier().verify_token(token)


def test_delete_tools_over_mcp(client):
    _, tok = connect(client)
    token = tok["access_token"]
    call = lambda tool, args=None: rpc(client, token, "tools/call", {"name": tool, "arguments": args or {}}).json()["result"]  # noqa: E731
    names = {t["name"]: t for t in rpc(client, token, "tools/list").json()["result"]["tools"]}
    assert all(names[n]["annotations"]["destructiveHint"] for n in ("delete_trip", "delete_receipt", "reset_household"))
    assert call("list_trips")["structuredContent"]["result"] == []
    assert call("delete_trip", {"trip_id": "nope"})["isError"] is True
    assert call("delete_receipt", {"receipt_key": "nope"})["isError"] is True
    assert call("reset_household", {"confirm": "no"})["isError"] is True
    assert call("reset_household", {"confirm": "APAGAR TUDO"})["structuredContent"]["deleted"] == 0


def test_sharing_and_forgot_tools_over_mcp(client):
    _, ana = connect(client, "alice")
    _, bia = connect(client, "bob")

    def call(tok, tool, args=None):
        return rpc(client, tok["access_token"], "tools/call", {"name": tool, "arguments": args or {}}).json()["result"]

    invite = call(ana, "invite_member")["structuredContent"]
    assert invite["members"] == 1 and invite["expires_in"]
    assert call(bia, "join_household", {"code": "wrong"})["isError"] is True
    assert call(bia, "join_household", {"code": invite["code"]})["structuredContent"] == {"joined": True, "members": 2}
    call(ana, "add_items", {"operation_id": "sh1", "items": [{"name": "café"}]})
    assert "café" in call(bia, "show_checklist")["content"][0]["text"]  # the same list for both people
    assert (
        call(
            ana,
            "set_section_order",
            {
                "order": [
                    "limpeza",
                    "hortifruti",
                    "mercearia",
                    "padaria",
                    "higiene",
                    "carnes",
                    "frios e laticínios",
                    "congelados",
                    "outros",
                ]
            },
        )["isError"]
        is False
    )
    assert call(ana, "answer_forgot", {"trip_id": "nope"})["isError"] is True


def test_tool_identity_helper(table, monkeypatch):
    from fastmcp.exceptions import ToolError

    from app.core import config as settings
    from app.mcp import server as mcp_server

    monkeypatch.setattr(mcp_server, "get_access_token", lambda: None)
    monkeypatch.setenv("ENV", "local")
    settings.get_settings.cache_clear()
    assert mcp_server._sub() == "dev-user"
    monkeypatch.setenv("ENV", "aws")
    settings.get_settings.cache_clear()
    with pytest.raises(ToolError):
        mcp_server._sub()
    settings.get_settings.cache_clear()


def test_list_receipts_and_not_bought_over_mcp(client):
    _, tok = connect(client)

    def call(tool, args=None):
        return rpc(client, tok["access_token"], "tools/call", {"name": tool, "arguments": args or {}}).json()["result"]

    assert call("list_receipts")["structuredContent"]["result"] == []
    call(
        "submit_receipt_lines",
        {
            "lines": [{"description": "PAO", "quantity": "1", "unit": "UN", "unit_price": 100, "total": 100}],
            "total": 100,
            "key": "mk",
        },
    )
    assert call("list_receipts")["structuredContent"]["result"][0]["key"] == "mk"
    item = call("add_items", {"operation_id": "mk1", "items": [{"name": "pão"}]})["structuredContent"]["result"][0]["id"]
    call("review_receipt", {"receipt_key": "mk", "alias_map": {"PAO": "pão"}})
    asked = call("close_trip", {"receipt_key": "mk"})["structuredContent"]
    assert asked["status"] == "needs_review" and asked["unticked_on_receipt"] == [item]
    answered = call("close_trip", {"receipt_key": "mk", "not_bought_item_ids": [item]})["structuredContent"]  # "I did not buy it"
    assert answered["status"] == "needs_leftover_decision"
    assert (
        call("close_trip", {"receipt_key": "mk", "not_bought_item_ids": [item], "keep_all": True})["structuredContent"]["status"]
        == "closed"
    )


def test_mcp_requires_token_and_challenges(client):
    r = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert r.status_code == 401 and "oauth-protected-resource" in r.headers["www-authenticate"]
    assert client.get("/mcp").status_code == 401
    assert client.get("/mcp", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/.well-known/oauth-authorization-server").json()["code_challenge_methods_supported"] == ["S256"]
    assert client.get("/.well-known/oauth-protected-resource").json()["resource"].endswith("/mcp")


def test_mcp_tools_act_on_the_approvers_household(client):
    _, tok = connect(client)
    token = tok["access_token"]
    names = {t["name"] for t in rpc(client, token, "tools/list").json()["result"]["tools"]}
    assert {
        "get_list",
        "add_items",
        "update_items",
        "remove_items",
        "set_checked",
        "show_checklist",
        "confirm_suggestion",
        "dismiss_suggestion",
        "save_price_quote",
        "import_receipt_qr",
        "submit_receipt_lines",
        "review_receipt",
        "close_trip",
        "get_spending",
    } <= names
    tools = rpc(client, token, "tools/list").json()["result"]["tools"]
    assert not any("household" in "".join(t["inputSchema"].get("properties", {})) for t in tools)  # no tool takes a household id
    out = call(
        client, token, "add_items", {"operation_id": "m1", "items": [{"name": "café", "unit_price": 1500, "aliases": ["coffee"]}]}
    )
    iid = out["structuredContent"]["result"][0]["id"]
    call(client, token, "set_checked", {"changes": [{"id": iid, "checked": True}]})
    lst = call(client, token, "get_list")["structuredContent"]
    assert lst["totals"]["in_cart"] == 1500
    assert "[x] 1 un café" in call(client, token, "show_checklist")["structuredContent"]["text"]
    assert call(client, token, "add_items", {"operation_id": "m2", "items": [{"name": "x", "unit": "dúzia"}]})["isError"] is True
    # the same person on the web sees the same list; someone else does not
    assert client.get("/api/list", headers=login(client, "alex")).json()["totals"]["in_cart"] == 1500
    assert client.get("/api/list", headers=login(client, "outra")).json()["sections"] == []
    for tool, args in [
        ("update_items", {"updates": [{"id": iid, "quantity": 2}]}),
        ("remove_items", {"ids": [iid]}),
        ("confirm_suggestion", {"product_id": "x", "operation_id": "o"}),
        ("dismiss_suggestion", {"product_id": "x"}),
        ("save_price_quote", {"name": "leite", "unit": "L", "unit_price": 500, "source_url": "https://x.example"}),
        (
            "submit_receipt_lines",
            {
                "lines": [{"description": "PAO", "quantity": "1", "unit": "UN", "unit_price": 100, "total": 100}],
                "total": 100,
                "key": "k",
            },
        ),
        ("review_receipt", {"receipt_key": "k", "alias_map": {"PAO": "pão"}}),
        ("close_trip", {"receipt_key": "k", "keep_all": True}),
        ("get_spending", {"start": "2000-01-01", "end": "2999-01-01"}),
        ("import_receipt_qr", {"url": "https://evil.example/x"}),
    ]:
        call(client, token, tool, args)
