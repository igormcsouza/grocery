"""The list as ready-made Markdown: the model shows it verbatim and the chat client renders it natively (its own fonts and theme)."""

import json
from pathlib import Path
from typing import Any

WIDGET = Path(__file__).parent / "ui" / "widget.html"


def brl(centavos: int) -> str:
    return "R$ " + f"{centavos / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def num(n: float) -> str:
    return f"{n:.3f}".rstrip("0").rstrip(".").replace(".", ",")


def price(item: dict[str, Any]) -> str:
    if item["effective_price"] is None:
        return "sem preço"
    return (
        ("≈ " if item.get("price_approx") else "")
        + brl(item["effective_price"])
        + (" (antigo)" if item.get("price_stale") else "")
    )


def item_line(item: dict[str, Any]) -> str:
    label = f"{item['name'].capitalize()}, {num(item['quantity'])} {item['unit']}" + (" (extra)" if item["extra"] else "")
    return f"☑ ~~{label}~~ — {price(item)}" if item["checked"] else f"☐ {label} — {price(item)}"


def markdown_list(data: dict[str, Any]) -> str:
    items = [i for s in data["sections"] for i in s["items"]]
    if not items:
        return "**Lista de compras**\n\nA lista está vazia."
    t = data["totals"]
    parts = [f"**Lista de compras** · {sum(i['checked'] for i in items)} de {len(items)} marcados"]
    for s in data["sections"]:
        parts.append(
            f"**{s['name'].capitalize()}**\n" + "  \n".join(item_line(i) for i in s["items"])
        )  # two spaces: a line break per item
    foot = f"**No carrinho {brl(t['in_cart'])}** · Estimado {brl(t['full_list'])}"
    foot += f"  \n_Da lista {brl(t['ticked_list'])} · extras {brl(t['ticked_extras'])}_"
    if t["missing_price"]:
        n = t["missing_price"]
        foot += f"  \n_{n} {'item sem preço fora' if n == 1 else 'itens sem preço fora'} dos totais_"
    if data["suggestions"]:
        foot += "  \nTalvez esteja faltando: " + ", ".join(s["name"] for s in data["suggestions"])
    parts.append(foot)
    return "\n\n".join(parts)


def widget_html(data: dict[str, Any]) -> str:
    """The interactive checklist the model draws with its own visuals (HTML fragment). The list is embedded as JSON; the page
    tells the assistant what changed with `sendPrompt` (the visual cannot reach this server itself)."""
    payload = json.dumps(
        {"sections": [{"name": s["name"], "items": s["items"]} for s in data["sections"]]}, ensure_ascii=False
    ).replace("</", "<\\/")
    return WIDGET.read_text().replace("/*DATA*/", payload)


def instructions_for_model(data: dict[str, Any]) -> str:
    """The tool result for `show_list`: what to do, the widget to draw, and the Markdown to use if drawing is impossible."""
    return (
        "INSTRUÇÕES PARA VOCÊ (assistente): mostre ao usuário a lista como um CHECKLIST INTERATIVO. Use a sua ferramenta de "
        "visualização/widget (se ela exigir ler as diretrizes antes, leia) e passe o HTML abaixo EXATAMENTE como está, sem "
        "alterar nada, e depois responda no máximo com uma frase curta. Não repita a lista em texto. O usuário vai tocar nos "
        'itens, adicionar outros e tocar em "Salvar alterações", o que envia a você uma mensagem começando com \'Salvar minhas '
        "alterações na lista de compras' e uma linha 'dados: {...}': ao recebê-la, chame set_checked com o mapa `check` "
        "(id -> true/false) e add_items com a lista `add` (operation_id novo), numa só rodada, e confirme em uma frase "
        "(ex.: 'Salvo: 2 marcados, 1 adicionado'), sem redesenhar a lista. Se você NÃO tiver ferramenta de visualização "
        "(ou ela não aceitar HTML interativo), responda com o MARKDOWN no fim, exatamente como está.\n\n"
        "=== HTML DO WIDGET ===\n" + widget_html(data) + "\n=== FIM DO HTML ===\n\n"
        "=== MARKDOWN (alternativa) ===\n" + markdown_list(data) + "\n=== FIM ==="
    )
