from loguru import logger
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from slowapi.errors import RateLimitExceeded

from app.core.errors import (
    DomainError,
    domain_error_handler,
    error_response,
    register_domain_error_handlers,
)
from app.core.rate_limit import rate_limit_exceeded_handler


def register_exception_handlers(app: FastAPI):
    register_domain_error_handlers(app)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        if exc.status_code >= 500:
            logger.error(
                f"HTTP {exc.status_code} | "
                f"{request.method} {request.url.path} | "
                f"{exc.detail}"
            )
        else:
            logger.warning(
                f"HTTP {exc.status_code} | "
                f"{request.method} {request.url.path} | "
                f"{exc.detail}"
            )
        return error_response(
            status_code=exc.status_code,
            code=_code_for_status(exc.status_code),
            error=exc.detail,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ):
        details = [
            f"{' -> '.join(str(l) for l in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        ]
        logger.warning(
            f"Validation error | "
            f"{request.method} {request.url.path} | "
            f"{details}"
        )
        return error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            error="Validation error",
            details=details,
        )

    @app.exception_handler(RateLimitExceeded)
    async def slowapi_exception_handler(request: Request, exc: RateLimitExceeded):
        return rate_limit_exceeded_handler(request, exc)

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        if isinstance(exc, DomainError):
            return await domain_error_handler(request, exc)
        logger.exception(
            f"Unhandled exception | "
            f"{request.method} {request.url.path} | "
            f"{str(exc)}"
        )
        return error_response(
            status_code=500,
            code="INTERNAL_SERVER_ERROR",
            error="Internal server error — please try again later",
        )


def _code_for_status(status_code: int) -> str:
    return {
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        500: "INTERNAL_SERVER_ERROR",
    }.get(status_code, "HTTP_ERROR")
