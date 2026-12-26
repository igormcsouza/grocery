from app.mcp.render import brl, item_line, markdown_list, num, price


def item(**o):
    return {"name": "tomate", "quantity": 1, "unit": "kg", "checked": False, "extra": False, "effective_price": 790, **o}


def data(sections, **t):
    totals = {"in_cart": 0, "full_list": 0, "ticked_list": 0, "ticked_extras": 0, "missing_price": 0, **t}
    return {"sections": [{"name": n, "items": i} for n, i in sections], "totals": totals, "suggestions": []}


def test_money_and_quantities_in_pt_br():
    assert brl(790) == "R$ 7,90" and brl(0) == "R$ 0,00" and brl(123450) == "R$ 1.234,50"
    assert num(1.5) == "1,5" and num(2) == "2" and num(0.356) == "0,356" and num(0.5) == "0,5"


def test_price_variants():
    assert price(item()) == "R$ 7,90"
    assert price(item(effective_price=None)) == "sem preço"
    assert price(item(price_approx=True, price_stale=True)) == "≈ R$ 7,90 (antigo)"


def test_item_lines_show_state_and_extras():
    assert item_line(item()) == "☐ Tomate, 1 kg — R$ 7,90"
    assert item_line(item(checked=True, quantity=1.5, name="banana")) == "☑ ~~Banana, 1,5 kg~~ — R$ 7,90"
    assert item_line(item(extra=True, name="chiclete", unit="un")) == "☐ Chiclete, 1 un (extra) — R$ 7,90"


def test_the_list_is_ready_to_show_as_is():
    d = data(
        [("hortifruti", [item(), item(name="banana", checked=True)]), ("mercearia", [item(name="café", effective_price=None, unit="pacote")])],
        in_cart=790, full_list=2370, ticked_list=790, missing_price=1,
    )  # fmt: skip
    md = markdown_list(d)
    assert md.splitlines()[0] == "**Lista de compras** · 1 de 3 marcados"
    assert "**Hortifruti**\n☐ Tomate, 1 kg — R$ 7,90  \n☑ ~~Banana, 1 kg~~ — R$ 7,90" in md
    assert "**Mercearia**\n☐ Café, 1 pacote — sem preço" in md
    assert "**No carrinho R$ 7,90** · Estimado R$ 23,70" in md
    assert "_Da lista R$ 7,90 · extras R$ 0,00_" in md and "_1 item sem preço fora dos totais_" in md


def test_plural_missing_prices_suggestions_and_the_empty_list():
    d = data([("outros", [item(effective_price=None)])], missing_price=3)
    d["suggestions"] = [{"name": "café"}, {"name": "leite"}]
    md = markdown_list(d)
    assert "_3 itens sem preço fora dos totais_" in md and "Talvez esteja faltando: café, leite" in md
    assert "sem preço fora" not in markdown_list(data([("outros", [item()])]))
    assert markdown_list(data([])) == "**Lista de compras**\n\nA lista está vazia."
