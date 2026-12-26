"""HTTP side of the MCP authorization server: discovery, registration, authorize, token, revocation, and the consent/connections API.
The protocol endpoints answer with RFC 6749 errors (`error`, `error_description`); the site-facing API uses problem+json."""

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app.core.config import get_settings
from app.core.db import Household
from app.core.exceptions import Conflict, NotFound
from app.core.security import current_user
from app.households.dependencies import current_household
from app.oauth.constants import ALREADY_CONNECTED, SCOPE, SPENDING_SCOPE
from app.oauth.dependencies import get_oauth
from app.oauth.exceptions import AlreadyConnected, OAuthError
from app.oauth.schemas import ConnectionOut, ConsentIn, ConsentOut, PendingOut
from app.oauth.service import OAuthStore

oauth_router = APIRouter()  # root level: Claude looks these up at fixed paths
api_router = APIRouter(prefix="/api/mcp")  # called by the site's consent and connections pages
Oauth, User, Home = Depends(get_oauth), Depends(current_user), Depends(current_household)
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _error(status: int, error: str, description: str) -> JSONResponse:
    return JSONResponse({"error": error, "error_description": description}, status_code=status, headers=NO_STORE)


def _from(exc: OAuthError, status: int = 400) -> JSONResponse:
    return _error(status, exc.error, exc.description)


def _redirect_error(redirect_uri: str, state: str | None, error: str, description: str) -> RedirectResponse:
    params = {"error": error, "error_description": description, **({"state": state} if state else {})}
    return RedirectResponse(f"{redirect_uri}?{urlencode(params)}", status_code=302)


# -- discovery ---------------------------------------------------------------------------------------------------------
@oauth_router.get("/.well-known/oauth-protected-resource")
@oauth_router.get("/.well-known/oauth-protected-resource/mcp")  # RFC 9728 path-suffixed form some clients try first
def protected_resource():
    base = get_settings().public_url
    return {"resource": f"{base}/mcp", "authorization_servers": [base]}


@oauth_router.get("/.well-known/oauth-authorization-server")
def authorization_server():
    base = get_settings().public_url
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "revocation_endpoint_auth_methods_supported": ["none"],  # left out, RFC 8414 means client_secret_basic
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SCOPE],
    }


# -- dynamic client registration (RFC 7591), public clients only -------------------------------------------------------
@oauth_router.post("/oauth/register")
async def register(request: Request, oauth: OAuthStore = Oauth):
    try:
        body = await request.json()
    except ValueError:
        return _error(400, "invalid_client_metadata", "Body must be valid JSON.")
    name = body.get("client_name") if isinstance(body, dict) else None
    uris = body.get("redirect_uris") if isinstance(body, dict) else None
    if not isinstance(name, str) or not isinstance(uris, list) or not all(isinstance(u, str) for u in uris):
        return _error(400, "invalid_client_metadata", "client_name and redirect_uris are required.")
    try:
        client = oauth.register(name, uris)
    except OAuthError as exc:
        return _from(exc)
    return JSONResponse(
        {
            **client,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
        status_code=201,
    )


# -- authorization: validate, park the request, send the user to the site to approve ------------------------------------
@oauth_router.get("/oauth/authorize")
def authorize(
    response_type: str | None = None,
    client_id: str | None = None,
    redirect_uri: str | None = None,
    code_challenge: str | None = None,
    code_challenge_method: str | None = None,
    state: str | None = None,
    scope: str | None = None,
    oauth: OAuthStore = Oauth,
):
    # Client and redirect_uri first: a failure here must never redirect anywhere.
    try:
        client = oauth.client(client_id or "")
    except OAuthError:
        return _error(400, "invalid_request", "Unknown client_id.")
    if redirect_uri not in client["redirect_uris"]:
        return _error(400, "invalid_request", "redirect_uri is not registered.")
    if response_type != "code":
        return _redirect_error(redirect_uri, state, "unsupported_response_type", "Use code.")
    if not state:
        return _redirect_error(redirect_uri, None, "invalid_request", "state is required.")
    try:
        pending_id = oauth.create_pending(client_id, redirect_uri, code_challenge or "", code_challenge_method, state, scope)
    except OAuthError as exc:
        return _redirect_error(redirect_uri, state, exc.error, exc.description)
    return RedirectResponse(f"{get_settings().public_url}/connect/?{urlencode({'p': pending_id})}", status_code=302)


async def _form(request: Request) -> dict[str, str] | None:
    """The non-empty fields of a form encoded body; None for any other content type."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/x-www-form-urlencoded":
        return None
    return {k: v for k, v in (await request.form()).items() if isinstance(v, str) and v}


# -- token endpoint (RFC 6749): authorization_code and refresh_token for public clients --------------------------------
@oauth_router.post("/oauth/token")
async def token(request: Request, oauth: OAuthStore = Oauth):
    if (form := await _form(request)) is None:
        return _error(400, "invalid_request", "Body must be form encoded.")
    client_id, grant = form.get("client_id"), form.get("grant_type")
    if client_id is None:
        return _error(401, "invalid_client", "client_id is required.")
    if grant not in {"authorization_code", "refresh_token"}:
        return _error(400, "unsupported_grant_type", "Unsupported grant_type.")
    try:
        oauth.client(client_id)
    except OAuthError:
        return _error(401, "invalid_client", "Unknown client.")
    try:
        if grant == "authorization_code":
            code, uri, verifier = (form.get(k) for k in ("code", "redirect_uri", "code_verifier"))
            if not (code and uri and verifier):
                return _error(400, "invalid_request", "code, redirect_uri, code_verifier required.")
            pair = oauth.exchange_code(code, client_id, uri, verifier)
        else:
            if not (refresh := form.get("refresh_token")):
                return _error(400, "invalid_request", "refresh_token is required.")
            pair = oauth.refresh(refresh, client_id)
    except OAuthError as exc:
        return _from(exc)
    return JSONResponse(
        {
            "access_token": pair.access_token,
            "token_type": pair.token_type,
            "expires_in": pair.expires_in,
            "refresh_token": pair.refresh_token,
            "scope": pair.scope,
        },
        headers=NO_STORE,
    )


# -- revocation (RFC 7009): a client gives up its own grant. `token_type_hint` is not needed, one lookup finds both kinds --
@oauth_router.post("/oauth/revoke")
async def revoke(request: Request, oauth: OAuthStore = Oauth):
    if (form := await _form(request)) is None:
        return _error(400, "invalid_request", "Body must be form encoded.")
    if (client_id := form.get("client_id")) is None:
        return _error(401, "invalid_client", "client_id is required.")
    try:
        oauth.client(client_id)
    except OAuthError:
        return _error(401, "invalid_client", "Unknown client.")
    if (value := form.get("token")) is None:
        return _error(400, "invalid_request", "token is required.")
    try:
        oauth.revoke_token(value, client_id)
    except OAuthError as exc:
        return _from(exc)
    return Response(status_code=200, headers=NO_STORE)


# -- the site's side: approve a pending request, list and revoke connections (signed-in user) ------------------
@api_router.get("/pending/{pending_id}", response_model=PendingOut)
def pending(pending_id: str, h: Household = Home, oauth: OAuthStore = Oauth):
    try:
        item = oauth.pending(pending_id)
        name = oauth.client(item["client_id"])["name"]
    except OAuthError:
        raise NotFound("authorization request is invalid or expired") from None
    taken = item["scope"] == SPENDING_SCOPE and oauth.spending_link(h.id) is not None
    return {"client_name": name, "scope": item["scope"], "already_connected": taken}


@api_router.post("/consent", response_model=ConsentOut)
def consent(body: ConsentIn, sub: str = User, _: Household = Home, oauth: OAuthStore = Oauth):  # Home: the user has one
    try:
        url = oauth.approve(body.pending_id, sub) if body.approve else oauth.deny(body.pending_id, sub)
    except AlreadyConnected:
        raise Conflict(ALREADY_CONNECTED) from None
    except OAuthError:
        raise NotFound("authorization request is invalid or expired") from None
    return {"redirect_url": url}


@api_router.get("/connections", response_model=list[ConnectionOut])
def connections(sub: str = User, h: Household = Home, oauth: OAuthStore = Oauth):
    return oauth.connections(sub, h.id)


@api_router.delete("/connections/{grant_id}", status_code=204)
def disconnect(grant_id: str, sub: str = User, h: Household = Home, oauth: OAuthStore = Oauth):
    oauth.disconnect(sub, h.id, grant_id)  # the caller's own grants, or their household's spending grant
    return Response(status_code=204)
