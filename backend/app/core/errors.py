from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from loguru import logger


class DomainError(Exception):
    status_code = 400
    code = "DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class NotFoundError(DomainError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(DomainError):
    status_code = 409
    code = "CONFLICT"


class ValidationError(DomainError):
    status_code = 422
    code = "VALIDATION_ERROR"


class InsufficientFundsError(DomainError):
    status_code = 400
    code = "INSUFFICIENT_FUNDS"


class UnauthenticatedError(DomainError):
    status_code = 401
    code = "UNAUTHENTICATED"


class ForbiddenError(DomainError):
    status_code = 403
    code = "FORBIDDEN"


class CsrfError(DomainError):
    status_code = 403
    code = "CSRF_ERROR"


class ExchangeRateUnavailableError(DomainError):
    status_code = 503
    code = "EXCHANGE_RATE_UNAVAILABLE"


class RateLimitedError(DomainError):
    status_code = 429
    code = "RATE_LIMITED"


class DatabaseUnavailableError(DomainError):
    status_code = 503
    code = "DATABASE_UNAVAILABLE"


@dataclass(frozen=True)
class ErrorPayload:
    error: str
    code: str
    status_code: int
    details: list[str]


def error_response(
    *,
    error: str,
    code: str,
    status_code: int,
    details: list[str] | None = None,
) -> JSONResponse:
    payload = ErrorPayload(
        error=error,
        code=code,
        status_code=status_code,
        details=details or [],
    )
    return JSONResponse(
        status_code=payload.status_code,
        content={
            "error": payload.error,
            "code": payload.code,
            "status_code": payload.status_code,
            "details": payload.details,
        },
    )


async def domain_error_handler(
    request: Request,
    exc: DomainError,
) -> JSONResponse:
    logger.warning(
        f"Domain error {exc.code} | "
        f"{request.method} {request.url.path} | {exc.message}"
    )
    return error_response(
        error=exc.message,
        code=exc.code,
        status_code=exc.status_code,
        details=exc.details,
    )


def register_domain_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, domain_error_handler)
