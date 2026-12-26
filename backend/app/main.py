import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import problem
from app.core.config import get_settings
from app.core.logging import RequestLogMiddleware, configure_logging
from app.dev import auth as dev_auth
from app.dev import host as dev_host
from app.dev import localdb
from app.households.router import router as households_router
from app.items.router import router as items_router
from app.mcp.server import build_http_app
from app.oauth.router import api_router as oauth_api_router
from app.oauth.router import oauth_router
from app.prices.router import router as prices_router
from app.receipts.router import router as receipts_router
from app.trips.router import connected as connected_router
from app.trips.router import router as trips_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    mcp_route, mcp_app = build_http_app()  # one per app: the MCP session manager can only run once

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.is_local and os.environ.get("AWS_ENDPOINT_URL"):
            localdb.ensure_table(settings.table)  # docker compose: the emulated DynamoDB starts empty
        async with mcp_app.router.lifespan_context(mcp_app):
            yield

    docs = {} if settings.is_local else {"docs_url": None, "redoc_url": None, "openapi_url": None}  # no API map in production
    app = FastAPI(title="Grocery MCP", lifespan=lifespan, **docs)
    app.router.routes.append(mcp_route)  # an explicit route, not a mount: POST /mcp answers without a redirect
    problem.install(app)

    @app.get("/api/health")
    @app.get("/healthz")  # container healthcheck
    def health() -> dict[str, str]:
        return {"status": "ok"}

    routers = (items_router, prices_router, receipts_router, trips_router, connected_router, households_router, oauth_router)
    for router in (*routers, oauth_api_router):
        app.include_router(router)
    if settings.is_local:  # in AWS, CloudFront serves web + API same-origin; no dev tokens
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])
        app.include_router(dev_auth.router)
        app.include_router(dev_host.router)
    app.add_middleware(RequestLogMiddleware)
    return app


app = create_app()
