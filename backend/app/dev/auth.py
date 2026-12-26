"""Local-only auth: a throwaway RSA keypair and a token-minting endpoint, so the real JWT
validation path runs in development without Cognito. Never mounted outside ENV=local."""

import time
from functools import lru_cache
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(prefix="/api/dev")


@lru_cache
def _private_key() -> RSAPrivateKey:
    path = Path(get_settings().dev_key_path)
    if path.exists():
        return serialization.load_pem_private_key(path.read_bytes(), None)  # type: ignore[return-value]
    key = rsa.generate_private_key(65537, 2048)
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return key


def public_key():
    return _private_key().public_key()


def mint(sub: str) -> str:
    s, now = get_settings(), int(time.time())
    claims = {"sub": sub, "username": sub, "iss": s.jwt_issuer, "aud": s.jwt_audience, "iat": now, "exp": now + 86400}
    return jwt.encode(claims, _private_key(), algorithm="RS256")


@router.post("/token")
def token(sub: str = "dev-user"):
    return {"token": mint(sub)}
