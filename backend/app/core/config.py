"""Environment-only settings (ENV, TABLE, JWKS_URL, ...). No config files, no secrets in code."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(populate_by_name=True, extra="ignore", frozen=True)

    env: str = Field("local", validation_alias="ENV")  # "local" enables the dev-token endpoint, CORS and /docs
    table: str = Field("grocery", validation_alias="TABLE")
    jwks_url: str | None = Field(None, validation_alias="JWKS_URL")  # the OIDC provider's JWKS; unset = sign-in not configured
    jwt_issuer: str = Field("grocery-dev", validation_alias="JWT_ISSUER")
    jwt_audience: str = Field("grocery-web", validation_alias="JWT_AUDIENCE")
    dev_key_path: str = Field(".dev-key.pem", validation_alias="DEV_KEY_PATH")
    cors_origin_list: str = Field("http://localhost:31850", validation_alias="CORS_ORIGINS")  # the Next dev server
    finance_app_redirect_uri: str = Field("", validation_alias="FINANCE_APP_REDIRECT_URI")  # unset: no finance app client
    public_url_raw: str = Field("http://localhost:31850", validation_alias="PUBLIC_URL")  # MCP/OAuth issuer, consent page

    @property
    def cors_origins(self) -> tuple[str, ...]:
        return tuple(filter(None, self.cors_origin_list.split(",")))

    @property
    def public_url(self) -> str:
        return self.public_url_raw.rstrip("/")

    @property
    def is_local(self) -> bool:
        return self.env == "local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
