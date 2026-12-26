"""Remote MCP server (FastMCP) at /mcp. Bearer tokens come from the app's own OAuth server (mcp_oauth); every tool acts
on the household of the user who approved the connection, and no tool takes a household id."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from fastmcp import FastMCP
from fastmcp.apps.config import AppConfig
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.tools import ToolResult
from mcp.types import Icon
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.db import Household
from app.core.dependencies import today
from app.core.exceptions import DomainError
from app.households import service as households_service
from app.households.dependencies import get_store, household_of
from app.items import service as items_service
from app.items.schemas import CheckChange, ItemSpec, ItemUpdate
from app.mcp.render import instructions_for_model, markdown_list
from app.oauth.constants import SCOPE
from app.oauth.dependencies import get_oauth
from app.oauth.exceptions import OAuthError
from app.prices import service as prices_service
from app.receipts import service as receipts_service
from app.receipts.schemas import ReceiptLine
from app.trips import service as trips_service


class Verifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            p = get_oauth().verify(token, SCOPE)  # a spending token is not good here
        except OAuthError:
            return None
        return AccessToken(token=token, client_id=p.client_id, scopes=[SCOPE], expires_at=None, subject=p.sub)


UI_URI = "ui://grocery/checklist.html"
UI_DIR = Path(__file__).parent / "ui"


@lru_cache
def checklist_html() -> str:
    """The in-chat checklist app, with the design tokens inlined (one self-contained document)."""
    return (UI_DIR / "checklist.html").read_text().replace("/*TOKENS*/", (UI_DIR / "tokens.css").read_text())


def _sub() -> str:
    token = get_access_token()
    if token is None and get_settings().is_local:
        return "dev-user"
    if token is None or not token.subject:
        raise ToolError("not signed in")
    return token.subject


def _household() -> Household:
    token = get_access_token()
    if token is None and get_settings().is_local:  # dev host / in-memory client: one fixed local user
        return household_of("dev-user")
    if token is None or not token.subject:  # unreachable behind the verifier; fail closed anyway
        raise ToolError("not signed in")
    return household_of(token.subject)


def _run(fn, *args: Any, **kw: Any):
    try:
        return fn(*args, **kw)
    except DomainError as e:
        raise ToolError(e.message) from None


def build_mcp() -> FastMCP:
    base = get_settings().public_url
    mcp = FastMCP("Grocery", auth=Verifier(), website_url=base, icons=[Icon(src=f"{base}/icon-512.png", mimeType="image/png", sizes=["512x512"])], instructions=(
        "Household grocery list. Save item names, sections and units in Brazilian Portuguese (pt-BR), whatever language the "
        "user spoke; pass the user's own wording as `aliases`. Units: un, kg, g, L, ml, pacote, caixa. Prices are integer centavos. "
        "Always pass a fresh `operation_id` (any unique string) when adding; reuse it only to retry. "
        "Suggest, never add on your own: add a suggestion only after the user confirms. "
        "SHOWING THE LIST: whenever the user asks to see, show, check or review the list (or what is missing, or the cart), call "
        "`show_list` and FOLLOW the instructions in its result: draw the interactive checklist with your own visual/widget tool using "
        "the HTML it provides, unchanged (or reply with its Markdown if you have no visual tool). When the user's message starts with "
        "'Salvar minhas alterações na lista de compras', it carries a `dados:` JSON line: apply it with `set_checked` (the `check` "
        "map) and `add_items` (the `add` list), then confirm in one short sentence without redrawing. Use `show_checklist` (a card "
        "inside the connector) only if the user explicitly asks for that. To change the list by chat (tick, add, remove) just do it "
        "with the tools. "
        "SHOPPING: the user may tick items on the web page while in the store (those ticks sync to the same list), so always read "
        "the list fresh instead of trusting earlier output. When they say they finished (e.g. 'terminei', 'acabei as compras', "
        "'finished shopping'): 1) `show_list` and mention what is still unticked; 2) ask for the receipt (the 44-digit access key, the "
        "QR link or a photo; read the key from a photo) and call `import_receipt_qr` (or `submit_receipt_lines` for a photo), then "
        "`review_receipt`; 3) `close_trip`, asking the user each question it returns (not bought / bought for unticked items on the "
        "receipt, confirm ticked ones missing from it, keep or remove each leftover); 4) ask 'Esqueceu algo?' and save the answer "
        "with `answer_forgot` (an empty list means nothing); 5) if `close_trip` returned `ask_payment`, also ask 'Como pagou? "
        "Débito/Pix ou crédito?' (or how much of it went on credit) and save it with `set_trip_payment`; unanswered, it all "
        "counts as debit/Pix/cash. "
        "`get_list` is only for you to read the data (to answer a question or decide what to change); never paste its result to the user."
    ))  # fmt: skip

    @mcp.tool
    def get_list() -> dict:
        """Read the list as data (sections, the four totals, 'Ainda faltam' names, suggestions) to reason about it or answer a
        question. It does NOT display anything to the user: when they want to see the list, call show_list instead."""
        return _run(items_service.get_list, _household(), today())

    @mcp.tool
    def add_items(operation_id: str, items: list[ItemSpec]) -> list[dict]:
        """Add items. Each: name (pt-BR), quantity, unit, optional unit_price (centavos), section, aliases (list), extra (bool).
        Retrying with the same operation_id never duplicates."""
        return _run(items_service.add_items, _household(), operation_id, items, today())

    @mcp.tool
    def update_items(updates: list[ItemUpdate]) -> list[dict]:
        """Update items by id: name, quantity, unit, unit_price (null clears), section, expected_version."""
        return _run(items_service.update_items, _household(), updates, today())

    @mcp.tool
    def remove_items(ids: list[str]) -> list[str]:
        """Remove items by id."""
        return _run(items_service.remove_items, _household(), ids)

    @mcp.tool
    def set_checked(changes: list[CheckChange]) -> list[dict]:
        """Tick or untick: [{id, checked, base_qty_rev?}]. Conflicts (removed or quantity changed) are reported per item."""
        return _run(items_service.set_checked, _household(), changes)

    @mcp.resource(UI_URI, app=AppConfig())
    def checklist_ui() -> str:
        """The interactive checklist (MCP App): ticks, adds, edits and removes items through this server's own tools."""
        return checklist_html()

    @mcp.tool
    def show_list() -> ToolResult:
        """ALWAYS use this when the user asks to see, show, view or check the list, what is missing, or the cart. The result
        tells you (the assistant) to draw the list as an interactive checklist with your own visual/widget tool, using the HTML it
        contains unchanged; follow it. If you have no visual tool, reply with the Markdown it also contains."""
        data = _run(items_service.get_list, _household(), today())
        return ToolResult(
            content=instructions_for_model(data), structured_content={"markdown": markdown_list(data), "list": data}
        )

    @mcp.tool(app=AppConfig(resource_uri=UI_URI))
    def show_checklist() -> ToolResult:
        """Show the grocery checklist as an INTERACTIVE card (tap to tick, add, edit, remove). Use it only when the user
        explicitly asks for an interactive or tappable checklist; for simply seeing the list use show_list. Do NOT repeat the
        list in text after it. If the client cannot render it, use the text and link it returns."""
        data = _run(items_service.get_list, _household(), today())
        lines = [
            f"{s['name'].upper()}\n"
            + "\n".join(f"[{'x' if i['checked'] else ' '}] {i['quantity']} {i['unit']} {i['name']}" for i in s["items"])
            for s in data["sections"]
        ]
        text = "\n\n".join(lines) or "Lista vazia"
        url = f"{get_settings().public_url}/"
        return ToolResult(content=f"{text}\n\n(Se a lista não aparecer, abra {url})", structured_content={"list": data, "text": text, "url": url, "totals": data["totals"]})  # fmt: skip

    @mcp.tool
    def confirm_suggestion(product_id: str, operation_id: str) -> list[dict]:
        """Add a suggested product, only after the user said yes."""
        return _run(items_service.confirm_suggestion, _household(), product_id, operation_id, today())

    @mcp.tool
    def dismiss_suggestion(product_id: str) -> str:
        """Hide a suggestion until that product is bought again."""
        _run(items_service.dismiss_suggestion, _household(), product_id, today())
        return "ok"

    @mcp.tool
    def save_price_quote(name: str, unit: str, unit_price: int, source_url: str, market: str | None = None) -> dict:
        """Save a web price (centavos) with its source URL; shown as 'web' with its date."""
        return _run(prices_service.save_price_quote, _household(), name, unit, unit_price, source_url, today(), market)

    @mcp.tool
    def import_receipt_qr(url: str) -> dict:
        """Import a receipt from its QR address or from the 44-digit access key printed on it (SEFAZ-CE only). Importing twice changes nothing."""
        return _run(receipts_service.import_receipt_qr, _household(), url, today())

    @mcp.tool
    def submit_receipt_lines(lines: list[ReceiptLine], total: int | None = None, key: str | None = None) -> dict:
        """Photo fallback: lines read from a receipt photo: [{code?, description, quantity, unit, unit_price, total}] in centavos."""
        return _run(receipts_service.submit_receipt_lines, _household(), lines, total, today(), key)

    @mcp.tool
    def review_receipt(receipt_key: str, alias_map: dict[str, str] | None = None) -> dict:
        """Match receipt lines to products. alias_map ({receipt text or code: pt-BR product}) teaches and remembers matches."""
        return _run(receipts_service.review_receipt, _household(), receipt_key, alias_map)

    @mcp.tool
    def close_trip(
        receipt_key: str | None = None, market: str | None = None, total_paid: int | None = None,
        bought_item_ids: list[str] | None = None, confirm_ticked: list[str] | None = None,
        leftovers: dict[str, str] | None = None, keep_all: bool = False, not_bought_item_ids: list[str] | None = None,
        paid_credit: int | None = None,
    ) -> dict:  # fmt: skip
        """Close the trip. May answer needs_review (receipt mismatches: ask the user, then resend bought_item_ids /
        not_bought_item_ids for unticked items that are on the receipt, and confirm_ticked for ticked ones missing from it) then needs_leftover_decision (ask keep or remove for each; leftovers={id: 'keep'|'remove'} or keep_all).
        paid_credit: centavos of the total paid by credit card, only if the user already said (0 = all debit/Pix/cash).
        When the result has ask_payment (the receipt does not say how it was paid), ask the user "Como pagou? Débito/Pix ou
        crédito?" (or a split) and save the answer with set_trip_payment."""
        return _run(
            trips_service.close_trip,
            _household(),
            today(),
            receipt_key,
            market,
            total_paid,
            bought_item_ids,
            confirm_ticked,
            leftovers,
            keep_all,
            not_bought_item_ids,
            paid_credit,
        )

    @mcp.tool
    def set_trip_payment(trip_id: str, paid_credit: int) -> dict:
        """Save how a closed trip was paid (the answer to "Como pagou? Débito/Pix ou crédito?"): paid_credit is the centavos
        paid by credit card, 0 for all debit/Pix/cash, the trip's total_paid for all credit, anything between for a split."""
        return _run(trips_service.set_trip_payment, _household(), trip_id, paid_credit)

    @mcp.tool
    def list_receipts() -> list[dict]:
        """Receipts already imported (also those the web page imported after being saved offline) and not yet used to close a trip."""
        return _run(receipts_service.list_receipts, _household())

    @mcp.tool
    def get_spending(start: str, end: str) -> dict:
        """Totals paid by closed trips bought between two ISO dates (purchase date from the receipt, else the day the trip was
        closed), split into paid_cash (debit/Pix/cash) and paid_credit (credit card)."""
        return _run(trips_service.get_spending, _household(), start, end)

    @mcp.tool
    def list_trips() -> list[dict]:
        """Closed trips, newest first (id, dates, market, total paid and its payment split): to find one to change or delete."""
        return _run(trips_service.list_trips, _household())

    @mcp.tool
    def invite_member() -> dict:
        """Create a one-day invite code for someone to join THIS household (they must have signed in to Grocery once, with
        nothing on their own list yet). Give the code to the user to pass on; the other person uses join_household."""
        h = _household()
        return {
            "code": _run(households_service.invite, h),
            "expires_in": "24 horas",
            "members": households_service.member_count(h),
        }

    @mcp.tool
    def join_household(code: str) -> dict:
        """Join another household with an invite code. Only possible while your own list is empty: afterwards you share
        the same list, prices and trips."""
        joined = _run(households_service.join, get_store(), _sub(), code.strip())
        return {"joined": True, "members": households_service.member_count(joined)}

    @mcp.tool
    def answer_forgot(trip_id: str, items: list[str] | None = None) -> dict:
        """Record the answer to "Esqueceu algo?" after a trip: pass the forgotten items (they go on the list), or an empty
        list for "nothing". Always ask the user and call this, so the answer is kept."""
        return _run(trips_service.answer_forgot, _household(), trip_id, items or [], today())

    @mcp.tool
    def set_section_order(order: list[str]) -> list[str]:
        """Reorder the sections the list is grouped by (every section exactly once), to match how the household shops."""
        return _run(items_service.set_section_order, _household(), order)

    @mcp.tool(annotations={"destructiveHint": True})
    def delete_trip(trip_id: str) -> dict:
        """Delete a closed trip with its receipt and the prices and purchases it recorded. Ask the user first."""
        return _run(trips_service.delete_trip, _household(), trip_id)

    @mcp.tool(annotations={"destructiveHint": True})
    def delete_receipt(receipt_key: str) -> dict:
        """Delete a receipt that was imported but not used to close a trip. Ask the user first."""
        return _run(receipts_service.delete_receipt, _household(), receipt_key)

    @mcp.tool(annotations={"destructiveHint": True})
    def reset_household(confirm: str) -> dict:
        """ERASE the whole household: list, products, prices, trips, receipts. Only when the user clearly asks to start over;
        confirm must be exactly "APAGAR TUDO". Members and access are kept."""
        return _run(households_service.reset_household, _household(), confirm)

    return mcp


class ChallengeOn401:
    """Rewrites WWW-Authenticate on a 401 to point at our protected-resource metadata (RFC 9728)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app, self.verifier = app, Verifier()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def rewrite(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] == 401:
                challenge = f'Bearer resource_metadata="{get_settings().public_url}/.well-known/oauth-protected-resource"'
                headers = [(k, v) for k, v in message["headers"] if k.lower() != b"www-authenticate"]
                message = {**message, "headers": [*headers, (b"www-authenticate", challenge.encode())]}
            await send(message)

        # Stateless FastMCP only routes POST/DELETE, so an unauthenticated GET would get 405 before auth ran.
        if scope["method"] == "GET":
            scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or await self.verifier.verify_token(token.strip()) is None:
                await JSONResponse({"error": "invalid_token"}, status_code=401)(scope, receive, rewrite)
                return
        await self.app(scope, receive, rewrite)


def build_http_app() -> tuple[Route, Any]:
    """(the /mcp route, the Starlette app whose lifespan the host app must run)."""
    http = build_mcp().http_app(path="/mcp", stateless_http=True, json_response=True, host_origin_protection=False)
    return Route("/mcp", endpoint=ChallengeOn401(http), methods=["GET", "POST", "DELETE"]), http
