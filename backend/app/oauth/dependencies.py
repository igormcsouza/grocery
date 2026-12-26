from functools import lru_cache

import boto3
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.db import Household
from app.core.exceptions import Unauthorized
from app.households.dependencies import get_store
from app.oauth.constants import SPENDING_SCOPE
from app.oauth.exceptions import OAuthError
from app.oauth.service import OAuthStore

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_oauth() -> OAuthStore:
    ddb = boto3.resource("dynamodb")
    settings = get_settings()
    return OAuthStore(ddb.Table(settings.table), ddb.meta.client, settings.finance_app_redirect_uri)


def spending_household(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Household:
    """The only door a `grocery:spending.read` token opens: the household its grant was approved for."""
    if not cred:
        raise Unauthorized("missing token")
    try:
        principal = get_oauth().verify(cred.credentials, SPENDING_SCOPE)
    except OAuthError:
        raise Unauthorized("invalid token") from None
    return get_store().household(principal.household_id)
