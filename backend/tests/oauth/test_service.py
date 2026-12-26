import pytest

from app.oauth import service as mcp_oauth
from app.oauth.dependencies import get_oauth
from app.oauth.exceptions import OAuthError
from app.oauth.service import _pkce_ok
from tests.helpers import REDIRECT, pkce


# -- OAuth store ------------------------------------------------------------------------------------------------------
def test_pkce_validation():
    assert not _pkce_ok("short", "x" * 43)
    verifier, challenge = pkce()
    assert _pkce_ok(verifier, challenge)
    assert not _pkce_ok(verifier, "A" * 43)


def test_registration_limits(table):
    o = get_oauth()
    with pytest.raises(OAuthError) as e:
        o.register("x" * 101, [REDIRECT])
    assert e.value.error == "invalid_client_metadata"
    with pytest.raises(OAuthError) as e:
        o.register("x", [])
    assert e.value.error == "invalid_redirect_uri"
    for _ in range(mcp_oauth.MAX_REGISTRATIONS_PER_HOUR):
        o.register("x", [REDIRECT])
    with pytest.raises(OAuthError) as e:
        o.register("x", [REDIRECT])
    assert e.value.error == "server_error"


def test_pending_validation_and_single_use(table):
    o = get_oauth()
    cid = o.register("c", [REDIRECT])["client_id"]
    _, challenge = pkce()
    for method, chal, scope, code in [
        ("plain", challenge, mcp_oauth.SCOPE, "invalid_request"),
        ("S256", "bad", mcp_oauth.SCOPE, "invalid_request"),
        ("S256", challenge, "other", "invalid_scope"),
    ]:
        with pytest.raises(OAuthError) as e:
            o.create_pending(cid, REDIRECT, chal, method, "s", scope)
        assert e.value.error == code
    with pytest.raises(OAuthError):
        o.pending("nope")
    pid = o.create_pending(cid, REDIRECT, challenge, "S256", "s", mcp_oauth.SCOPE)
    assert "access_denied" in o.deny(pid, "alex")
    with pytest.raises(OAuthError):
        o.approve(pid, "alex")  # already decided
    pid2 = o.create_pending(cid, REDIRECT, challenge, "S256", "s", mcp_oauth.SCOPE)
    pid3 = o.create_pending(cid, REDIRECT, challenge, "S256", "s", mcp_oauth.SCOPE)
    o._consume = lambda pk: False  # lost the race for the single-use request
    with pytest.raises(OAuthError):
        o.approve(pid3, "alex")
    del o._consume
    o.approve(pid2, "alex")
    with pytest.raises(OAuthError):
        o.pending(pid2)


def test_code_exchange_failures_revoke_the_grant(table):
    o = get_oauth()
    cid = o.register("c", [REDIRECT])["client_id"]
    verifier, challenge = pkce()
    with pytest.raises(OAuthError):
        o.exchange_code("unknown", cid, REDIRECT, verifier)
    pid = o.create_pending(cid, REDIRECT, challenge, "S256", "s", mcp_oauth.SCOPE)
    from urllib.parse import parse_qs, urlparse

    code = parse_qs(urlparse(o.approve(pid, "alex")).query)["code"][0]
    with pytest.raises(OAuthError):
        o.exchange_code(code, cid, REDIRECT, "w" * 64)  # wrong verifier burns the code
    with pytest.raises(OAuthError):
        o.exchange_code(code, cid, REDIRECT, verifier)


def test_refresh_failures(table):
    o = get_oauth()
    cid, tok = None, None
    verifier, challenge = pkce()
    cid = o.register("c", [REDIRECT])["client_id"]
    pid = o.create_pending(cid, REDIRECT, challenge, "S256", "s", mcp_oauth.SCOPE)
    from urllib.parse import parse_qs, urlparse

    code = parse_qs(urlparse(o.approve(pid, "alex")).query)["code"][0]
    tok = o.exchange_code(code, cid, REDIRECT, verifier)
    with pytest.raises(OAuthError):
        o.refresh("nope", cid)
    with pytest.raises(OAuthError):
        o.refresh(tok.access_token, cid)  # an access token is not a refresh token
    with pytest.raises(OAuthError):
        o.refresh(tok.refresh_token, "other-client")
    grant = o.connections("alex", "h")[0]["id"]
    o.revoke("alex", grant)
    with pytest.raises(OAuthError):
        o.refresh(tok.refresh_token, cid)
    o.revoke("alex", "unknown-grant")  # no-op, never creates a stub
    with pytest.raises(OAuthError):
        o.verify(tok.access_token, mcp_oauth.SCOPE)
    with pytest.raises(OAuthError):
        o.verify("nope", mcp_oauth.SCOPE)
