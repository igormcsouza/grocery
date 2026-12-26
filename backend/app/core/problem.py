"""RFC 9457 `application/problem+json` for every error the API raises. One handler for domain exceptions, one for request
validation; framework HTTP errors and unexpected failures use the same shape and never leak a stack trace.
(The OAuth endpoints keep the RFC 6749 `{error, error_description}` shape: they return it, they do not raise.)"""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import DomainError, Unauthorized

MEDIA_TYPE = "application/problem+json"
log = logging.getLogger("app.error")


def problem(request: Request, status: int, detail: str, headers: dict[str, str] | None = None, **extra: object) -> JSONResponse:
    body = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
    }
    return JSONResponse({**body, **extra}, status_code=status, media_type=MEDIA_TYPE, headers=headers)


def domain_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    return problem(request, exc.status, exc.message, {"WWW-Authenticate": "Bearer"} if isinstance(exc, Unauthorized) else None)


def validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"]} for e in exc.errors()]  # never echo the input back
    return problem(request, 422, "Request validation failed", errors=errors)


def http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    return problem(request, exc.status_code, str(exc.detail), dict(exc.headers or {}))


def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error", exc_info=exc)
    return problem(request, 500, "Internal server error")


def install(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, domain_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(Exception, unexpected_error)
