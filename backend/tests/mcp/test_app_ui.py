"""The in-chat checklist (MCP App) and the local dev host that lets it run without Claude."""

import pytest
from fastapi.testclient import TestClient

from app.mcp.server import UI_URI, checklist_html
from tests.helpers import connect, rpc


@pytest.fixture
def client(table):
    from app.main import create_app

    with TestClient(create_app(), base_url="http://localhost:8000") as c:
        yield c


def test_checklist_app_is_a_self_contained_document():
    html = checklist_html()
    assert "/*TOKENS*/" not in html and "--primary" in html  # design tokens are inlined
    for needle in (
        "ui/initialize",
        "ui/notifications/tool-result",
        "tools/call",
        "set_checked",
        "add_items",
        "update_items",
        "remove_items",
        "Tentar de novo",
    ):
        assert needle in html
    assert "http://" not in html.replace("http://www.w3.org", "") and "https://" not in html  # no external requests


def test_tool_and_resource_advertise_the_app(client):
    _, tok = connect(client)
    token = tok["access_token"]
    tools = {t["name"]: t for t in rpc(client, token, "tools/list").json()["result"]["tools"]}
    assert tools["show_checklist"]["_meta"]["ui"]["resourceUri"] == UI_URI
    show, read = (" ".join(tools[n]["description"].split()) for n in ("show_checklist", "get_list"))  # docstrings wrap lines
    assert "explicitly asks for an interactive" in show and "Do NOT repeat the list" in show
    assert "does NOT display anything" in read and "call show_list instead" in read
    shown = " ".join(tools["show_list"]["description"].split())
    assert "ALWAYS use this" in shown and "draw the list as an interactive checklist with your own visual/widget tool" in shown
    assert "reply with the Markdown it also contains" in shown
    assert "ui" not in tools["show_list"].get("_meta", {})  # plain text: no frame to go wrong
    resources = rpc(client, token, "resources/list").json()["result"]["resources"]
    assert [(r["uri"], r["mimeType"]) for r in resources] == [(UI_URI, "text/html;profile=mcp-app")]
    read = rpc(client, token, "resources/read", {"uri": UI_URI}).json()["result"]["contents"][0]
    assert read["mimeType"] == "text/html;profile=mcp-app" and "ui/initialize" in read["text"]


def test_show_checklist_returns_the_list_for_the_app_and_text_for_the_model(client):
    _, tok = connect(client)
    token = tok["access_token"]
    call = lambda tool, args=None: rpc(client, token, "tools/call", {"name": tool, "arguments": args or {}}).json()["result"]  # noqa: E731
    call("add_items", {"operation_id": "ui1", "items": [{"name": "café", "section": "mercearia", "unit_price": 1590}]})
    r = call("show_checklist")
    assert r["structuredContent"]["list"]["sections"][0]["items"][0]["name"] == "café"
    assert r["structuredContent"]["totals"]["full_list"] == 1590
    text = r["content"][0]["text"]
    assert "[ ] 1 un café" in text and "Se a lista não aparecer" in text and "grocery" in text or "localhost" in text


def test_dev_host_runs_the_real_tools_as_the_dev_user(client):
    assert "MCP Apps dev host" in client.get("/dev/host").text
    assert client.get("/dev/app").text == checklist_html()
    added = client.post("/dev/tools/add_items", json={"operation_id": "d1", "items": [{"name": "leite"}]}).json()
    assert added["isError"] is False
    listed = client.post("/dev/tools/get_list", json={}).json()
    assert listed["structuredContent"]["remaining"] == ["leite"]
    bad = client.post("/dev/tools/add_items", json={"operation_id": "d2", "items": [{"name": "x", "unit": "dúzia"}]}).json()
    assert bad["isError"] is True


def test_server_instructions_send_the_model_to_the_card_when_the_list_is_asked_for(client):
    _, tok = connect(client)
    init = rpc(
        client,
        tok["access_token"],
        "initialize",
        {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
    ).json()["result"]
    icon = init["serverInfo"]["icons"][0]  # shown next to the connector in the client's connections list
    assert icon["src"].endswith("/icon-512.png") and icon["mimeType"] == "image/png" and init["serverInfo"]["websiteUrl"]
    text = init["instructions"]
    assert "call `show_list`" in text and "FOLLOW the instructions in its result" in text and "never paste its result" in text
    assert (
        "'Salvar minhas alterações na lista de compras'" in text
        and "`set_checked` (the `check` map)" in text
        and "`add_items` (the `add` list)" in text
    )
    assert "Use `show_checklist` (a card inside the connector) only if the user explicitly asks" in text
    assert (
        "'terminei'" in text and "answer_forgot" in text and "import_receipt_qr" in text and "tick items on the web page" in text
    )  # the shop-then-tell-Claude flow


def test_show_list_tells_the_model_to_draw_the_checklist_and_carries_the_data(client):
    _, tok = connect(client)
    token = tok["access_token"]

    def call(tool, args=None):
        return rpc(client, token, "tools/call", {"name": tool, "arguments": args or {}}).json()["result"]

    empty = call("show_list")["content"][0]["text"]
    assert "A lista está vazia" in empty and "=== HTML DO WIDGET ===" in empty
    call(
        "add_items",
        {"operation_id": "sl1", "items": [{"name": "café", "section": "mercearia", "unit": "pacote", "unit_price": 1590}]},
    )
    r = call("show_list")
    text = r["content"][0]["text"]
    assert text.startswith("INSTRUÇÕES PARA VOCÊ (assistente)") and "Claude" not in text and "EXATAMENTE como está" in text
    assert "sendPrompt(m)" in text and '"name": "mercearia"' in text or '"name":"mercearia"' in text
    assert "=== MARKDOWN (alternativa) ===" in text and "**Mercearia**\n☐ Café, 1 pacote — R$ 15,90" in text
    assert (
        r["structuredContent"]["markdown"].startswith("**Lista de compras**")
        and r["structuredContent"]["list"]["totals"]["full_list"] == 1590
    )


def test_the_widget_embeds_the_list_safely():
    from app.mcp.render import widget_html

    data = {
        "sections": [
            {
                "name": "outros",
                "items": [
                    {
                        "id": "1",
                        "name": "</script><b>x",
                        "quantity": 1,
                        "unit": "un",
                        "checked": False,
                        "extra": False,
                        "effective_price": None,
                    }
                ],
            }
        ]
    }
    html = widget_html(data)
    assert "</script><b>x" not in html and "<\\/script>" in html  # an item name can never close the script tag
    import json
    import re

    embedded = re.search(r"const DATA=(.*);\nconst brl", html).group(1)
    assert json.loads(embedded.replace("<\\/", "</"))["sections"][0]["items"][0]["name"] == "</script><b>x"
    assert "/*DATA*/" not in html and "sendPrompt(m)" in html


def test_dev_widget_page_renders_the_list_in_both_themes(client):
    client.post("/dev/tools/add_items", json={"operation_id": "w1", "items": [{"name": "arroz"}]})
    light, dark = client.get("/dev/widget"), client.get("/dev/widget?dark=true")
    assert "window.sendPrompt" in light.text and "--page:#fff" in light.text and "--page:#212121" in dark.text
    assert "window.sendPrompt" not in client.get("/dev/widget?nosend=true").text  # a client without sendPrompt
    assert '"name":"arroz"' in light.text.replace(" ", "")


def test_nothing_the_model_reads_is_specific_to_one_assistant(client):
    _, tok = connect(client)
    token = tok["access_token"]
    init = rpc(
        client,
        token,
        "initialize",
        {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
    ).json()["result"]
    tools = rpc(client, token, "tools/list").json()["result"]["tools"]
    read = " ".join([init["instructions"], *(t["description"] for t in tools)])
    assert "Claude" not in read and "ChatGPT" not in read and "Gemini" not in read  # works with any model that calls tools
