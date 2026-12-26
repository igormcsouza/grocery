"""A receipt page fragment and QR addresses shared by the receipt tests."""

KEY = "23" + "1" * 42
GOOD = f"http://nfce.sefaz.ce.gov.br/pages/ShowNFCe.html?p={KEY}|2|1|1|ABC"  # QR v2: access key, version, env, CSC id, hash

PAGE = """
<html><body><table id="tabResult">
<tr id="Item + 1"><td><span class="txtTit">LEITE INTEGRAL 1L</span><span class="RCod">(Código: 7891234 )</span>
<span class="Rqtd"><strong>Qtd.:</strong>2,0000</span><span class="RUN"><strong>UN: </strong>UN</span>
<span class="RvlUnit"><strong>Vl. Unit.:</strong>&nbsp;4,99</span></td>
<td class="txtTit noWrap">Vl. Total <br><span class="valor">9,98</span></td></tr>
<tr id="Item + 2"><td><span class="txtTit">BANANA PRATA</span><span class="RCod">(Código: 12 )</span>
<span class="Rqtd"><strong>Qtd.:</strong>1,2500</span><span class="RUN"><strong>UN: </strong>KG</span>
<span class="RvlUnit"><strong>Vl. Unit.:</strong>&nbsp;6,00</span></td>
<td class="txtTit noWrap">Vl. Total <br><span class="valor">7,50</span></td></tr>
</table><div id="totalNota"><label>Qtd. total de itens:</label><span class="totalNumb">2</span><label>Valor a pagar R$:</label><span class="totalNumb txtMax">17,48</span><span class="totalNumb txtTitR">Valor pago R$:</span><span class="totalNumb">17,48</span></div></body></html>
"""


def with_payment(rows: list[tuple[str, str]], issued: str = "") -> str:
    """PAGE plus the payment block (and optionally the emission line) as the national NFC-e page prints them."""
    paid = "".join(
        f'<div id="linhaTotal"><label class="tx">{method}</label><span class="totalNumb">{amount}</span></div>'
        for method, amount in rows
    )
    taxes = (
        '<div id="linhaTotal" class="spcTop"><label class="txtObs">Tributos R$</label>'
        '<span class="totalNumb txtObs">1,00</span></div>'
    )
    info = f"<ul><li><strong>Emissão: </strong>{issued} - Via Consumidor</li></ul>" if issued else ""
    return PAGE.replace("</div></body>", f"{paid}{taxes}</div>{info}</body>")
