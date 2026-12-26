"""JWT validation. Cognito (JWKS) in AWS; the local dev keypair when ENV=local.
One code path in both - only the signing-key source differs."""

from functools import lru_cache

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import Unauthorized, Unavailable
from app.dev import auth as devauth

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url)


def _signing_key(token: str):
    s = get_settings()
    if s.jwks_url:
        return _jwks_client(s.jwks_url).get_signing_key_from_jwt(token).key
    if s.is_local:
        return devauth.public_key()
    raise Unavailable("sign-in is not configured")  # no identity provider: fail closed


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    """Returns the authenticated user's `sub`, or raises 401."""
    if not cred:
        raise Unauthorized("missing token")
    s = get_settings()
    try:
        claims = jwt.decode(
            cred.credentials,
            _signing_key(cred.credentials),
            algorithms=["RS256"],
            audience=s.jwt_audience,
            issuer=s.jwt_issuer,
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        raise Unauthorized("invalid token") from None
    return claims["sub"]
