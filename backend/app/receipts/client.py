"""SEFAZ-CE NFC-e client. The consult page is an AngularJS shell: the data comes from a JSON API the page POSTs to
(`/nfce/api/notasFiscal/qrcodev3/` needs only the access key; v2 also needs the CSC id and hash printed in the QR).
The response carries an HTML fragment (`xml`) with the item rows, which `parser.parse` reads. Verified against a real receipt
on 2026-12-01. The state serves plain HTTP only, so line totals are cross-checked and the user reviews the result.
The consumer block and raw HTML are discarded: only item lines and totals leave this module."""

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from app.core.exceptions import Invalid
from app.receipts.constants import (
    API_HOST,
    API_PATHS,
    MAX_BYTES,
    PAGE_PATHS,
    PRODUCTION,
    RATE_PER_MINUTE,
    TIMEOUT,
)

_calls: list[float] = []
_KEY = re.compile(r"\d{44}")


def parse_request(text: str) -> tuple[str, dict[str, str]]:
    """(access key, POST body) from a QR address, or from a bare 44-digit access key (QR v3 needs nothing else)."""
    text = text.strip()
    if _KEY.fullmatch(text):
        return text, {"chave_acesso": text, "versao_qrcode": "3", "tipo_ambiente": PRODUCTION}
    u = urllib.parse.urlsplit(text)
    if (
        u.scheme not in ("http", "https")
        or u.hostname != API_HOST
        or u.port not in (None, 80, 443)
        or u.path.lower() not in PAGE_PATHS
    ):
        raise Invalid("receipt address is not a SEFAZ-CE NFC-e address")
    parts = urllib.parse.parse_qs(u.query).get("p", [""])[0].split("|")
    if not _KEY.fullmatch(parts[0]):
        raise Invalid("receipt address has no access key")
    key, version, env = parts[0], (parts[1:2] or [""])[0], (parts[2:3] or [""])[0]
    if version not in API_PATHS or env != PRODUCTION:
        raise Invalid("only production NFC-e QR codes (version 2 or 3) are supported")
    body = {"chave_acesso": key, "versao_qrcode": version, "tipo_ambiente": env}
    if version == "2":
        names = (
            ["dia_data_emissao", "valor_total_nfce", "digVal", "identificador_csc", "codigo_hash"]
            if key[34] == "9"
            else ["identificador_csc", "codigo_hash"]
        )
        values = parts[3:]
        if len(values) != len(names) or not all(values):
            raise Invalid("receipt address is incomplete")
        body |= dict(zip(names, values, strict=True))
    return key, body


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # a redirect from this API is never expected: it surfaces as an HTTP error
        return None


def _rate_limit(now: float | None = None) -> None:
    now = time.time() if now is None else now
    _calls[:] = [t for t in _calls if now - t < 60]
    if len(_calls) >= RATE_PER_MINUTE:
        raise Invalid("too many receipt imports, try again in a minute")
    _calls.append(now)


def fetch(text: str) -> str:
    """The receipt's HTML fragment, from the exact SEFAZ-CE API host only (time, size and rate limited)."""
    _, body = parse_request(text)
    _rate_limit()
    req = urllib.request.Request(
        f"http://{API_HOST}{API_PATHS[body['versao_qrcode']]}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "grocery-mcp"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT) as r:
            raw = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise Invalid(f"receipt service answered {e.code}") from None
    except (urllib.error.URLError, TimeoutError):
        raise Invalid("receipt service could not be reached") from None
    if len(raw) > MAX_BYTES:
        raise Invalid("receipt response is too large")
    try:
        data = json.loads(raw)
    except ValueError:
        raise Invalid("receipt service answered something unexpected") from None
    if erro := data.get("erro") if isinstance(data, dict) else None:
        raise Invalid("SEFAZ: " + html.unescape(re.sub(r"<[^>]+>", "", str(erro))))
    if not isinstance(data, dict) or not isinstance(data.get("xml"), str):
        raise Invalid("receipt service answered something unexpected")
    return data["xml"]
