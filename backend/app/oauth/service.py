"""OAuth 2.1 authorization server for the remote MCP (Claude and ChatGPT connectors).

A connector needs only the MCP URL: Claude registers itself (RFC 7591), sends the user to the Grocery site to approve
(they are already signed in there through the OIDC provider), then exchanges a PKCE code for tokens. Every approval is a *grant*
bound to the Grocery user (`sub`) who approved it, so each Claude account connects separately and can be revoked alone.

The finance app is a known client with its own read-only scope (ADR-026). Its grant is also bound to the household it was
approved for, and a household has at most one: the `MCPLINK#` record names it.

Only SHA-256 digests of codes and tokens are stored. Single-use things (codes, refresh tokens) are consumed with a
conditional write; reusing one is treated as theft and revokes the whole grant.
"""

import base64
import contextlib
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from app.households.service import household_id_of
from app.oauth.constants import (
    ACCESS_TTL,
    ALLOWED_REDIRECTS,
    ALREADY_CONNECTED,
    CHALLENGE,
    CHATGPT_CALLBACK,
    CLIENT,
    CLIENT_TTL,
    CODE,
    CODE_KEEP,
    CODE_TTL,
    FINANCE_APP_ID,
    FINANCE_APP_NAME,
    FINANCE_APP_REDIRECT,
    GOOGLE_REDIRECT,
    GRANT,
    LINK,
    LOOPBACK_CALLBACK,
    MAX_CLIENT_NAME,
    MAX_REDIRECT_URIS,
    MAX_REGISTRATIONS_PER_HOUR,
    PENDING,
    PENDING_TTL,
    RATE,
    REFRESH_TTL,
    SCOPE,
    SPENDING_SCOPE,
    TOKEN,
    VERIFIER,
)
from app.oauth.exceptions import AlreadyConnected, OAuthError


def redirect_allowed(uri: str) -> bool:
    return (
        uri in ALLOWED_REDIRECTS
        or CHATGPT_CALLBACK.fullmatch(uri) is not None
        or GOOGLE_REDIRECT.fullmatch(uri) is not None
        or LOOPBACK_CALLBACK.fullmatch(uri) is not None
    )


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    scope: str
    expires_in: int = ACCESS_TTL
    token_type: str = "Bearer"


@dataclass
class Principal:
    sub: str
    grant_id: str
    client_id: str
    household_id: str | None = None  # set for spending grants only


def now() -> int:
    return int(time.time())


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _secret() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def _pkce_ok(verifier: str, challenge: str) -> bool:
    if VERIFIER.fullmatch(verifier) is None or CHALLENGE.fullmatch(challenge) is None:
        return False
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(digest, challenge)


def _invalid_grant() -> OAuthError:
    # One fixed text for every cause, so a response reveals nothing about why a grant was refused.
    return OAuthError("invalid_grant", "The authorization grant is invalid, expired or revoked.")


class OAuthStore:
    def __init__(self, table: Any, client: Any, finance_redirect: str = ""):
        self._t, self._client = table, client  # `client` is the resource-level client: it takes plain Python values
        self._finance_redirect = finance_redirect

    def _get(self, pk: str, sk: str = "META") -> dict[str, Any] | None:
        # consistent: a revocation or a household change must count on the very next request
        return self._t.get_item(Key={"PK": pk, "SK": sk}, ConsistentRead=True).get("Item")

    def _put(self, pk: str, sk: str = "META", **attrs: Any) -> dict[str, Any]:
        item = {"PK": pk, "SK": sk, **attrs}
        self._t.put_item(Item=item)
        return item

    def _consume(self, pk: str) -> bool:
        """Single use: True for the first caller while unexpired, False for everyone after."""
        try:
            self._t.update_item(
                Key={"PK": pk, "SK": "META"},
                UpdateExpression="SET used = :t",
                ConditionExpression="used = :f AND expires_at > :now",
                ExpressionAttributeValues={":t": True, ":f": False, ":now": now()},
            )
        except self._client.exceptions.ConditionalCheckFailedException:
            return False
        return True

    # -- clients -------------------------------------------------------------------------------------------------------
    def register(self, name: str, redirect_uris: list[str]) -> dict[str, Any]:
        if len(name) > MAX_CLIENT_NAME:
            raise OAuthError("invalid_client_metadata", f"client_name must have at most {MAX_CLIENT_NAME} characters.")
        if not redirect_uris or len(redirect_uris) > MAX_REDIRECT_URIS:
            raise OAuthError("invalid_redirect_uri", f"Between 1 and {MAX_REDIRECT_URIS} redirect_uris are required.")
        if not all(redirect_allowed(uri) for uri in redirect_uris):  # exact match, no normalisation
            raise OAuthError("invalid_redirect_uri", "redirect_uri is not registered for this server.")
        hour = now() // 3600
        try:
            self._t.update_item(
                Key={"PK": RATE + str(hour), "SK": "META"},
                UpdateExpression="ADD cnt :one SET #ttl = :ttl",
                ConditionExpression="attribute_not_exists(cnt) OR cnt < :max",
                ExpressionAttributeNames={"#ttl": "ttl"},
                ExpressionAttributeValues={":one": 1, ":max": MAX_REGISTRATIONS_PER_HOUR, ":ttl": (hour + 2) * 3600},
            )
        except self._client.exceptions.ConditionalCheckFailedException:
            raise OAuthError("server_error", "Client registration is temporarily unavailable.") from None
        client_id = _secret()
        self._put(
            CLIENT + client_id,
            name=name,
            redirect_uris=list(redirect_uris),
            expires_at=now() + CLIENT_TTL,
            ttl=now() + CLIENT_TTL,
        )
        return {"client_id": client_id, "client_name": name, "redirect_uris": list(redirect_uris)}

    def client(self, client_id: str) -> dict[str, Any]:
        """A known or registered client, with the one scope it may ask for."""
        if client_id == FINANCE_APP_ID:  # never in the table: registration only hands out random ids
            if FINANCE_APP_REDIRECT.fullmatch(self._finance_redirect) is None:
                raise OAuthError("invalid_client", "Unknown client.")  # not configured: fail closed
            return {"name": FINANCE_APP_NAME, "redirect_uris": [self._finance_redirect], "scope": SPENDING_SCOPE}
        item = self._get(CLIENT + client_id)
        if item is None or item["expires_at"] <= now():
            raise OAuthError("invalid_client", "Unknown client.")
        return {**item, "scope": SCOPE}

    # -- authorization request -> user approval -> code ----------------------------------------------------------------
    def create_pending(
        self, client_id: str, redirect_uri: str, challenge: str, method: str | None, state: str, scope: str | None
    ) -> str:
        if method != "S256":
            raise OAuthError("invalid_request", "code_challenge_method must be S256.")
        if CHALLENGE.fullmatch(challenge) is None:
            raise OAuthError("invalid_request", "code_challenge is malformed.")
        allowed = self.client(client_id)["scope"]
        if (scope := scope or allowed) != allowed:
            raise OAuthError("invalid_scope", f"Only the scope {allowed} is supported.")
        pending_id = _secret()
        expires = now() + PENDING_TTL
        self._put(
            PENDING + pending_id,
            client_id=client_id,
            redirect_uri=redirect_uri,
            challenge=challenge,
            state=state,
            scope=scope,
            used=False,
            expires_at=expires,
            ttl=expires,
        )
        return pending_id

    def pending(self, pending_id: str) -> dict[str, Any]:
        item = self._get(PENDING + pending_id)
        if item is None or item["used"] or item["expires_at"] <= now():
            raise OAuthError("invalid_request", "Unknown or expired authorization request.")
        return item

    def approve(self, pending_id: str, sub: str) -> str:
        """The signed-in user `sub` approves: returns the redirect URL carrying the one-time code."""
        item = self.pending(pending_id)
        household = {}
        if item["scope"] == SPENDING_SCOPE:
            if (hid := household_id_of(self._t, sub)) is None:
                raise OAuthError("invalid_request", "Unknown household.")
            if self.spending_link(hid):
                raise AlreadyConnected("access_denied", ALREADY_CONNECTED)  # the request stays open: revoke, then retry
            household = {"household_id": hid}
        if not self._consume(PENDING + pending_id):
            raise OAuthError("invalid_request", "Unknown or expired authorization request.")
        code = _secret()
        self._put(
            CODE + _sha(code),
            sub=sub,
            grant_id=_secret(),
            client_id=item["client_id"],
            redirect_uri=item["redirect_uri"],
            challenge=item["challenge"],
            scope=item["scope"],
            used=False,
            expires_at=now() + CODE_TTL,
            ttl=now() + CODE_KEEP,  # used codes linger so a replay can be recognised
            **household,
        )
        return _with_query(item["redirect_uri"], {"code": code, "state": item["state"]})

    def deny(self, pending_id: str, sub: str) -> str:
        item = self.pending(pending_id)
        self._consume(PENDING + pending_id)
        params = {"error": "access_denied", "state": item["state"]}
        hid = household_id_of(self._t, sub)
        if item["scope"] == SPENDING_SCOPE and hid and self.spending_link(hid):
            params["error_description"] = ALREADY_CONNECTED  # lets the finance app say why
        return _with_query(item["redirect_uri"], params)

    # -- tokens --------------------------------------------------------------------------------------------------------
    def _token_put(
        self, kind: str, secret: str, sub: str, grant_id: str, client_id: str, scope: str, life: int
    ) -> dict[str, Any]:
        return {
            "PK": TOKEN + _sha(secret),
            "SK": "META",
            "kind": kind,
            "sub": sub,
            "grant_id": grant_id,
            "client_id": client_id,
            "scope": scope,
            "used": False,
            "expires_at": now() + life,
            "ttl": now() + life,
        }

    def _pair(self, sub: str, grant_id: str, client_id: str, scope: str) -> tuple[TokenPair, list[dict[str, Any]]]:
        access, refresh = _secret(), _secret()
        items = [
            self._token_put("access", access, sub, grant_id, client_id, scope, ACCESS_TTL),
            self._token_put("refresh", refresh, sub, grant_id, client_id, scope, REFRESH_TTL),
        ]
        return TokenPair(access, refresh, scope), items

    def _write(self, items: list[dict[str, Any]], *ops: dict[str, Any]) -> None:
        """All or nothing: plain puts, plus any conditional operations."""
        name = self._t.name
        self._client.transact_write_items(TransactItems=[*({"Put": {"TableName": name, "Item": i}} for i in items), *ops])

    def revoke(self, sub: str, grant_id: str) -> None:
        with contextlib.suppress(self._client.exceptions.ConditionalCheckFailedException):
            self._t.update_item(
                Key={"PK": f"MCP#{sub}", "SK": GRANT + grant_id},
                UpdateExpression="SET revoked = :t",
                ConditionExpression="attribute_exists(PK)",  # unknown grant: no-op, never create a stub
                ExpressionAttributeValues={":t": True},
            )

    def revoke_token(self, token: str, client_id: str) -> None:
        """RFC 7009: any access or refresh token of the client ends its whole grant. Unknown tokens change nothing."""
        item = self._get(TOKEN + _sha(token))
        if item is None:
            return
        if item["client_id"] != client_id:
            raise _invalid_grant()
        self.revoke(item["sub"], item["grant_id"])

    def _live_grant(self, sub: str, grant_id: str) -> dict[str, Any] | None:
        """The grant if it still works. A spending grant whose approver left the household is revoked for good."""
        grant = self._get(f"MCP#{sub}", GRANT + grant_id)
        if grant is None or grant["revoked"]:
            return None
        if grant.get("scope") != SPENDING_SCOPE:
            return grant
        link = self._get(LINK + grant["household_id"])
        if household_id_of(self._t, sub) != grant["household_id"]:  # it never follows the user to another household
            self.revoke(sub, grant_id)
            return None
        return grant if link and link["grant_id"] == grant_id else None

    def spending_link(self, household_id: str) -> dict[str, Any] | None:
        """The grant (with its holder's `sub`) that connects this household right now, if any."""
        link = self._get(LINK + household_id)
        if link is None:
            return None
        grant = self._live_grant(link["sub"], link["grant_id"])
        if grant is None or grant["ttl"] <= now():  # DynamoDB deletes expired records late
            return None
        return {**grant, "sub": link["sub"]}

    def _claim(self, household_id: str, sub: str, grant_id: str) -> dict[str, Any]:
        """The transaction step that makes this grant the household's only one; fails if someone else got there first."""
        old = self._get(LINK + household_id)
        if self.spending_link(household_id):
            raise AlreadyConnected("invalid_grant", ALREADY_CONNECTED)
        put: dict[str, Any] = {
            "TableName": self._t.name,
            "Item": {"PK": LINK + household_id, "SK": "META", "sub": sub, "grant_id": grant_id},
            "ConditionExpression": "attribute_not_exists(PK)",
        }
        if old:  # replace only the dead link we just looked at
            put |= {"ConditionExpression": "grant_id = :old", "ExpressionAttributeValues": {":old": old["grant_id"]}}
        return {"Put": put}

    def exchange_code(self, code: str, client_id: str, redirect_uri: str, verifier: str) -> TokenPair:
        pk = CODE + _sha(code)
        item = self._get(pk)
        if item is None:
            raise _invalid_grant()
        match = item["client_id"] == client_id and item["redirect_uri"] == redirect_uri and _pkce_ok(verifier, item["challenge"])
        if match and self._consume(pk):
            sub, grant_id, scope = item["sub"], item["grant_id"], item["scope"]
            pair, records = self._pair(sub, grant_id, client_id, scope)
            grant = {
                "PK": f"MCP#{sub}",
                "SK": GRANT + grant_id,
                "client_id": client_id,
                "client_name": self.client(client_id)["name"],
                "scope": scope,
                "created_at": now(),
                "revoked": False,
                "ttl": now() + REFRESH_TTL,
            }
            ops = []
            if scope == SPENDING_SCOPE:
                grant["household_id"] = hid = item["household_id"]
                if household_id_of(self._t, sub) != hid:
                    raise _invalid_grant()
                ops = [self._claim(hid, sub, grant_id)]
            try:
                self._write([*records, grant], *ops)
            except self._client.exceptions.TransactionCanceledException:
                raise _invalid_grant() from None
            return pair
        self._consume(pk)  # burn the code even on a bad attempt; if it was already used this is a replay
        self.revoke(item["sub"], item["grant_id"])
        raise _invalid_grant()

    def refresh(self, refresh_token: str, client_id: str) -> TokenPair:
        pk = TOKEN + _sha(refresh_token)
        item = self._get(pk)
        if item is None or item["kind"] != "refresh" or item["client_id"] != client_id:
            raise _invalid_grant()
        if self._live_grant(item["sub"], item["grant_id"]) is None:
            raise _invalid_grant()
        if not self._consume(pk):
            self.revoke(item["sub"], item["grant_id"])  # a rotated or expired refresh token came back: assume it leaked
            raise _invalid_grant()
        pair, records = self._pair(item["sub"], item["grant_id"], client_id, item.get("scope", SCOPE))
        extend = {
            "Update": {
                "TableName": self._t.name,
                "Key": {"PK": f"MCP#{item['sub']}", "SK": GRANT + item["grant_id"]},
                "UpdateExpression": "SET #ttl = :ttl",
                "ConditionExpression": "revoked = :f",  # a revocation that raced us wins
                "ExpressionAttributeNames": {"#ttl": "ttl"},
                "ExpressionAttributeValues": {":ttl": now() + REFRESH_TTL, ":f": False},
            }
        }
        try:
            self._write(records, extend)
        except self._client.exceptions.TransactionCanceledException:
            raise _invalid_grant() from None
        return pair

    def verify(self, access_token: str, scope: str) -> Principal:
        """The caller behind an access token that carries exactly `scope`."""
        item = self._get(TOKEN + _sha(access_token))
        invalid = OAuthError("invalid_token", "The access token is invalid, expired or revoked.")
        if item is None or item["kind"] != "access" or item["expires_at"] <= now() or item.get("scope", SCOPE) != scope:
            raise invalid
        grant = self._live_grant(item["sub"], item["grant_id"])
        if grant is None:
            raise invalid
        return Principal(item["sub"], item["grant_id"], item["client_id"], grant.get("household_id"))

    # -- the user's connections ----------------------------------------------------------------------------------------
    def connections(self, sub: str, household_id: str) -> list[dict[str, Any]]:
        """The user's own chat connections, plus the household's spending grant whichever member approved it."""
        rows = self._t.query(
            KeyConditionExpression="PK = :p AND begins_with(SK, :g)", ExpressionAttributeValues={":p": f"MCP#{sub}", ":g": GRANT}
        )["Items"]
        live = [r for r in rows if not r["revoked"] and r.get("scope", SCOPE) == SCOPE]
        if shared := self.spending_link(household_id):
            live.append(shared)
        return [
            {
                "id": r["SK"].removeprefix(GRANT),
                "name": r["client_name"],
                "scope": r.get("scope", SCOPE),
                "created_at": int(r["created_at"]),
            }
            for r in sorted(live, key=lambda r: -r["created_at"])
        ]

    def disconnect(self, sub: str, household_id: str, grant_id: str) -> None:
        """Revoke one of the caller's own grants, or their household's spending grant."""
        shared = self.spending_link(household_id)
        holder = shared["sub"] if shared and shared["SK"] == GRANT + grant_id else sub
        self.revoke(holder, grant_id)


def _with_query(url: str, params: dict[str, str]) -> str:
    return f"{url}?{urlencode(params)}"
